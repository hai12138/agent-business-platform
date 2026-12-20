import { expect, it } from 'vitest';
import { referenceOf, withReference } from './FieldReferencePicker';
import { decodeRuntimeField } from '../data/workflow-runtime';

const id = '00000000-0000-4000-8000-000000000009';

it('sets and removes the reference inside the structured validation text', () => {
  const set = withReference('{"max_length":80}', { table_id: id, field: 'f2' });
  expect(JSON.parse(set)).toEqual({ max_length: 80, reference: { table_id: id, field: 'f2' } });
  expect(referenceOf(set)).toEqual({ table_id: id, field: 'f2' });
  expect(JSON.parse(withReference(set, null))).toEqual({ max_length: 80 });
  expect(withReference(withReference('', { table_id: id, field: 'f1' }), null)).toBe('');
  expect(referenceOf('not json')).toBeNull();
});

it('keeps a field reference when decoding a runtime form field', () => {
  const field = decodeRuntimeField({ id, label: '供应商', section: '', field_type: 'text', required: true, readonly: false, value: null,
    validation: { minimum: null, maximum: null, min_length: null, max_length: null, choices: [], reference: { table_id: id, field: 'f1' } } });
  expect(field.validation.reference).toEqual({ table_id: id, field: 'f1' });
  const plain = decodeRuntimeField({ id, label: 'x', section: '', field_type: 'text', required: false, readonly: false, value: null, validation: { minimum: null, maximum: null, min_length: null, max_length: null, choices: [] } });
  expect(plain.validation.reference).toBeUndefined();
});
