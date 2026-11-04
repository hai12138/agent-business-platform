import { DataError, type RecordModel } from './contracts';
import type { RoleAssignmentDto } from './http';
import type { RoleAdministrationService } from './role-administration';

type Store = Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>;
type Port = Pick<RoleAdministrationService, 'revoke' | 'assignments'>;
export type RevocationState = { phase: 'idle' | 'confirm' | 'pending' | 'unknown' | 'done'; assignmentId: string | null; message: string };

/** The marker contains only an exact relationship ID; recovery always reads current server facts. */
export class RoleMemberRevocation {
  private readonly key: string;
  private state: RevocationState;
  private listeners = new Set<() => void>();
  private busy = false;
  constructor(private role: RecordModel, private port: Port, private storage?: Store) {
    this.key = 'role-revocation:v1:' + role.module + ':' + role.id;
    let assignmentId: string | null = null;
    try { assignmentId = storage?.getItem(this.key) ?? null; } catch { /* Reading facts remains available. */ }
    this.state = { phase: assignmentId ? 'unknown' : 'idle', assignmentId, message: '' };
  }
  snapshot = () => this.state;
  subscribe = (listener: () => void) => { this.listeners.add(listener); return () => { this.listeners.delete(listener); }; };
  private set(state: RevocationState) { this.state = state; this.listeners.forEach(listener => listener()); }
  select(row: RoleAssignmentDto) {
    if (this.busy || this.state.phase === 'unknown') return;
    if (row.role_id !== this.role.id || row.role_kind !== (this.role.module === 'business-roles' ? 'business' : 'platform') || row.status !== 'active') throw new DataError('validation', '请选择当前角色的有效成员关系');
    this.set({ phase: 'confirm', assignmentId: row.id, message: '' });
  }
  cancel() { if (!this.busy && this.state.phase === 'confirm') this.set({ phase: 'idle', assignmentId: null, message: '' }); }
  async submit() {
    const id = this.state.assignmentId;
    if (this.busy || this.state.phase !== 'confirm' || !id) return;
    this.busy = true;
    try {
      this.storage?.setItem(this.key, id);
      this.set({ phase: 'pending', assignmentId: id, message: '' });
      await this.port.revoke(this.role, id);
      this.storage?.removeItem(this.key);
      this.set({ phase: 'done', assignmentId: id, message: '成员关系已撤销' });
    } catch (error) {
      this.set({ phase: 'unknown', assignmentId: id, message: error instanceof Error ? error.message : '撤销结果待核实' });
    } finally { this.busy = false; }
  }
  async recover() {
    const id = this.state.assignmentId;
    if (this.busy || this.state.phase !== 'unknown' || !id) return;
    this.busy = true;
    try {
      const rows = await this.port.assignments(this.role);
      const exact = rows.find(row => row.id === id && row.role_id === this.role.id && row.role_kind === (this.role.module === 'business-roles' ? 'business' : 'platform'));
      if (!exact || exact.status === 'disabled' && !exact.revoked_at) {
        this.set({ phase: 'unknown', assignmentId: id, message: '尚未读到原成员关系的有效状态，请稍后核实。' });
        return;
      }
      this.storage?.removeItem(this.key);
      this.set({ phase: 'done', assignmentId: id, message: exact.status === 'disabled' ? '已核实成员关系撤销' : '读取时该成员关系仍有效。' });
    } catch (error) {
      this.set({ phase: 'unknown', assignmentId: id, message: error instanceof Error ? error.message : '成员关系读取失败' });
    } finally { this.busy = false; }
  }
}
