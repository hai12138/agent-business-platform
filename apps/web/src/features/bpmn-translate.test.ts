import { expect, it } from 'vitest';
import { PopupEntries } from 'bpmn-js/lib/features/popup-menu/PopupEntries';
import * as replaceOptions from 'bpmn-js/lib/features/replace/ReplaceOptions';
import paletteSource from 'bpmn-js/lib/features/palette/PaletteProvider.js?raw';
import contextPadSource from 'bpmn-js/lib/features/context-pad/ContextPadProvider.js?raw';
import replaceMenuSource from 'bpmn-js/lib/features/popup-menu/ReplaceMenuProvider.js?raw';
import alignSource from 'bpmn-js/lib/features/align-elements/AlignElementsContextPadProvider.js?raw';
import distributeSource from 'bpmn-js/lib/features/distribute-elements/DistributeElementsMenuProvider.js?raw';
import drilldownSource from 'bpmn-js/lib/features/drilldown/DrilldownOverlayBehavior.js?raw';
import feedbackSource from 'bpmn-js/lib/features/modeling-feedback/ModelingFeedback.js?raw';
import { translateBpmn } from './bpmn-translate';

function replacementLabels(value: unknown): string[] {
  if (!value || typeof value !== 'object') return [];
  if ('label' in value) {
    if (typeof value.label === 'string') return [value.label];
    if (typeof value.label === 'function') return [value.label({ children: [] }), value.label({ children: [{}] })];
  }
  return Object.values(value).flatMap(replacementLabels);
}

it('covers the installed BPMN menu catalog and translated provider templates', () => {
  // Resolve through the package import, not a machine-specific node_modules layout.
  const sources = [paletteSource, contextPadSource, replaceMenuSource, alignSource, distributeSource, drilldownSource];
  const templates = sources.flatMap(source => [...source.matchAll(/\b_?translate\(\s*'([^']*)'\s*[,)]/g)].map(match => match[1]));
  const feedback = [...feedbackSource.matchAll(/_ERR_MSG = '([^']*)'/g)].map(match => match[1]);
  const keys = [...new Set([
    ...Object.values(PopupEntries).map(entry => entry.label),
    ...replacementLabels(replaceOptions), ...templates, ...feedback,
    ...['left', 'center', 'right', 'top', 'middle', 'bottom'].map(alignment => 'Align elements ' + alignment),
    'Search in diagram',
  ])];
  expect(keys.length).toBeGreaterThan(100);
  expect(keys.filter(key => translateBpmn(key) === key)).toEqual([]);
});

it('interpolates translated templates without translating a user-owned element name', () => {
  const replacements = Object.freeze({ element: 'Task {unknown} / 原始 ID' });
  expect(translateBpmn('Open {element}', replacements)).toBe('打开 Task {unknown} / 原始 ID');
  expect(translateBpmn('Open {element}')).toBe('打开 {element}');
  expect(translateBpmn('Open {element}', { element: '' })).toBe('打开 {element}');
});

it('preserves unknown templates and missing tokens while applying the original interpolation', () => {
  expect(translateBpmn('Unmapped {id} / {missing}', { id: 'Task' })).toBe('Unmapped Task / {missing}');
  expect(translateBpmn('Unmapped value')).toBe('Unmapped value');
  expect(translateBpmn('constructor')).toBe('constructor');
  expect(translateBpmn('__proto__')).toBe('__proto__');
});
