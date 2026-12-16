import assert from 'node:assert/strict'
import test from 'node:test'
import { displayLabel, formatDuration, formatNumber, publicRepository } from '../src/utils/format.ts'

test('Unavailable data is distinct from a measured zero', () => {
  assert.equal(formatNumber(null), '—')
  assert.equal(formatNumber(0), '0')
  assert.equal(formatDuration(null), '—')
  assert.equal(formatDuration(0), '0 ms')
})

test('Durations render in appropriate units', () => {
  assert.equal(formatDuration(120), '120 ms')
  assert.equal(formatDuration(2500), '2.5 s')
  assert.equal(formatDuration(126000), '2m 6s')
})

test('Engine and workflow labels are readable', () => {
  assert.equal(displayLabel('API'), 'API')
  assert.equal(displayLabel('DATA_QUALITY'), 'Database quality')
  assert.equal(displayLabel('TIMED_OUT'), 'Timed out')
})

test('Only direct HTTPS GitHub repository links are accepted', () => {
  assert.equal(publicRepository('https://github.com/example/project'), 'https://github.com/example/project')
  for (const value of ['', 'https://github.com.attacker.test/a/b', 'https://github.com/user', 'javascript:alert(1)', 'https://user:token@github.com/a/b']) {
    assert.equal(publicRepository(value), null)
  }
})
