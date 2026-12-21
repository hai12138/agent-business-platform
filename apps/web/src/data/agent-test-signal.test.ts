import { describe, expect, it, vi } from 'vitest';
import { agentTestSignal } from './agent-test-signal';

describe('agent test change signal', () => {
  it('delivers only to listeners of the notified version', () => {
    const a = vi.fn(), b = vi.fn();
    const offA = agentTestSignal.subscribe('v-a', a), offB = agentTestSignal.subscribe('v-b', b);
    agentTestSignal.notify('v-a');
    expect(a).toHaveBeenCalledTimes(1);
    expect(b).not.toHaveBeenCalled();
    offA(); offB();
  });
  it('stops after unsubscribe and removes empty sets', () => {
    const a = vi.fn();
    const off = agentTestSignal.subscribe('v-c', a);
    off(); off();
    agentTestSignal.notify('v-c');
    expect(a).not.toHaveBeenCalled();
    const again = vi.fn(), offAgain = agentTestSignal.subscribe('v-c', again);
    agentTestSignal.notify('v-c');
    expect(again).toHaveBeenCalledTimes(1);
    offAgain();
  });
  it('lets a throwing listener not block the others', () => {
    const after = vi.fn();
    const offs = [agentTestSignal.subscribe('v-d', () => { throw new Error('boom'); }), agentTestSignal.subscribe('v-d', after)];
    expect(() => agentTestSignal.notify('v-d')).not.toThrow();
    expect(after).toHaveBeenCalledTimes(1);
    offs.forEach(off => off());
  });
  it('is safe when a listener unsubscribes during notify', () => {
    const second = vi.fn();
    let offFirst = () => undefined as void;
    offFirst = agentTestSignal.subscribe('v-e', () => offFirst());
    const offSecond = agentTestSignal.subscribe('v-e', second);
    agentTestSignal.notify('v-e');
    agentTestSignal.notify('v-e');
    expect(second).toHaveBeenCalledTimes(2);
    offSecond();
  });
  it('notifying a version nobody listens to does nothing', () => {
    expect(() => agentTestSignal.notify('nobody')).not.toThrow();
  });
});
