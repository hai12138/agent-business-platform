export const contract = 'platform-dsh-gateway/1';
export const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
export const object = value => value !== null && typeof value === 'object' && !Array.isArray(value);
export function keys(value, expected) {
  return object(value) && Object.keys(value).length === expected.length &&
    expected.every(key => Object.hasOwn(value, key));
}
export function validRequest(value) {
  return keys(value, ['contract_version', 'execution_id', 'capability_id', 'capability_version',
    'mode', 'tool', 'principal_ref', 'context', 'input', 'idempotency_key', 'timeout_ms']) &&
    value.contract_version === '1' && uuid.test(value.execution_id) && uuid.test(value.principal_ref) &&
    typeof value.capability_id === 'string' && /^[\w.:-]{1,200}$/.test(value.capability_id) &&
    typeof value.capability_version === 'string' && /^[\w.-]{1,50}$/.test(value.capability_version) &&
    ['query', 'action'].includes(value.mode) && value.tool === `platform_${value.mode}` &&
    keys(value.context, ['request_id', 'trace_id', 'decision_ref', 'environment']) &&
    ['request_id', 'trace_id', 'decision_ref'].every(key => uuid.test(value.context[key])) &&
    value.context.environment === 'TEST' && keys(value.input, ['invocation_ref']) &&
    uuid.test(value.input.invocation_ref) && typeof value.idempotency_key === 'string' &&
    /^[\w.:-]{1,200}$/.test(value.idempotency_key) && Number.isInteger(value.timeout_ms) &&
    value.timeout_ms >= 50 && value.timeout_ms <= 30000;
}
