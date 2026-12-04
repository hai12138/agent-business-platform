import { useCallback, useState } from 'react';
import { DataError } from '../data/contracts';
import { defaultDataAccessNote, fieldLabels, loadDataAccess, ruleKey, saveDataAccess, scopeLabels, type DataAccessFields, type DataAccessRule, type DataAccessScope, type DataAccessState } from '../data/business-data-access';
import { describeSubjects, emptySubjectForm, subjectsOf, type SubjectForm } from '../data/subjects';
import { Alert, Button, Card, Empty, Modal, Radio, Skeleton, Table } from '../ui/components';
import { useRuntimeRead } from './RuntimeInteraction';
import { SubjectPicker } from './SubjectPicker';

const failure = (reason: unknown) => reason instanceof DataError && reason.code === 'conflict' ? '规则已被他人修改，请刷新后重试' : reason instanceof Error ? reason.message : '保存失败，请稍后重试';

/** 数据权限: who may see process data of this Business, over which processes and which node fields. */
export const dataQaAccessNote = '默认：未添加规则时，只有管理员可以使用这个问数模型';
export const dataQaAccessEmpty = { title: '暂无规则', description: '新增规则，让指定人员或部门可以使用这个问数模型。' };

export function BusinessDataAccess({ businessId, readonly, variant = 'process' }: { businessId: string; readonly?: boolean; variant?: 'process' | 'data_qa' }) {
  const qa = variant === 'data_qa';
  const read = useCallback(() => loadDataAccess(businessId), [businessId]);
  const state = useRuntimeRead(read);
  const [editing, setEditing] = useState<{ index: number; form: SubjectForm; scope: DataAccessScope; fields: DataAccessFields }>();
  const [saving, setSaving] = useState(false), [error, setError] = useState('');
  const data: DataAccessState | undefined = state.data;
  const persist = async (rules: DataAccessRule[]) => {
    if (!data) return;
    setSaving(true); setError('');
    try { await saveDataAccess(businessId, data, rules); setEditing(undefined); state.reload(); }
    catch (reason) { setError(failure(reason)); }
    finally { setSaving(false); }
  };
  const add = () => { setError(''); setEditing({ index: -1, form: emptySubjectForm(), scope: qa ? 'all' : 'participants', fields: qa ? 'all_nodes' : 'own_nodes' }); };
  const edit = (index: number) => {
    const rule = data!.rules[index]; const form = emptySubjectForm();
    if (rule.subject.kind === 'person') form.persons = [...rule.subject.user_ids];
    else if (rule.subject.kind === 'org_unit') { form.units = [...rule.subject.unit_ids]; form.descendants = rule.subject.include_descendants; }
    else if (rule.subject.of === 'applicant') form.applicantLeader = true; else form.previousLeader = true;
    setError(''); setEditing({ index, form, scope: rule.scope, fields: rule.fields });
  };
  const save = () => {
    if (!editing || !data) return;
    const subjects = subjectsOf(editing.form);
    if (!subjects.length) { setError('请选择人员、部门或部门负责人'); return; }
    const made = subjects.map(subject => ({ subject, scope: editing.scope, fields: editing.fields }));
    const kept = data.rules.filter((_, index) => index !== editing.index);
    const unique = new Map([...kept, ...made].map(rule => [ruleKey(rule), rule]));
    void persist([...unique.values()]);
  };
  const remove = (index: number) => void persist(data!.rules.filter((_, at) => at !== index));
  return <Card title="数据权限" actions={<Button disabled={readonly || !data || saving} onClick={add}>新增规则</Button>}>
    <p className="muted">{qa ? dataQaAccessNote : defaultDataAccessNote}</p>
    {error && !editing && <Alert tone="red">{error}</Alert>}
    {state.loading && !data ? <Skeleton /> : state.error ? <Alert tone="red">{state.error}</Alert> : !data?.rules.length ? <Empty title={qa ? dataQaAccessEmpty.title : '暂无自定义规则'} description={qa ? dataQaAccessEmpty.description : '可新增规则，让指定人员或部门查看更多流程数据。'} /> :
      <Table rows={data.rules.map((rule, index) => ({ rule, index }))} rowKey={row => ruleKey(row.rule)} columns={[
        { key: 'subject', title: '谁', render: row => describeSubjects([row.rule.subject]) },
        ...(qa ? [] : [
          { key: 'scope', title: '范围', render: (row: { rule: DataAccessRule }) => scopeLabels[row.rule.scope] },
          { key: 'fields', title: '字段', render: (row: { rule: DataAccessRule }) => fieldLabels[row.rule.fields] },
        ]),
        { key: 'actions', title: '操作', render: row => <><Button variant="secondary" disabled={readonly || saving} onClick={() => edit(row.index)}>编辑</Button> <Button variant="secondary" disabled={readonly || saving} onClick={() => remove(row.index)}>删除</Button></> },
      ]} />}
    {editing && <Modal open title={editing.index < 0 ? '新增数据权限规则' : '编辑数据权限规则'} scrollBody width={720} dismissible={!saving} onClose={() => setEditing(undefined)}
      footer={<><Button variant="secondary" disabled={saving} onClick={() => setEditing(undefined)}>取消</Button><Button disabled={saving} onClick={save}>{saving ? '保存中…' : '保存'}</Button></>}>
      <div className="stack">
        {error && <Alert tone="red">{error}</Alert>}
        <SubjectPicker form={editing.form} onChange={next => setEditing({ ...editing, form: next })} disabled={saving} />
        {!qa && <><strong>范围</strong>
        {(Object.keys(scopeLabels) as DataAccessScope[]).map(key => <Radio key={key} name="data-access-scope" label={scopeLabels[key]} checked={editing.scope === key} onChange={() => setEditing({ ...editing, scope: key })} />)}
        </>}
        {!qa && <><strong>字段</strong>
        {(Object.keys(fieldLabels) as DataAccessFields[]).map(key => <Radio key={key} name="data-access-fields" label={fieldLabels[key]} checked={editing.fields === key} onChange={() => setEditing({ ...editing, fields: key })} />)}
        </>}
      </div>
    </Modal>}
  </Card>;
}
