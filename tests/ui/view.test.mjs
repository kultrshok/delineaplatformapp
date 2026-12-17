// Tests for the UI page logic with fake foundry-js responses. Run: node --test tests/ui
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { buildRequest, readResponse, describeStatus, DEFINITION_ID, PAGE_SIZE } from '../../app/ui/pages/delinea-console/src/view.js';

test('connection check asks for one folder', () => {
	assert.deepEqual(buildRequest('check'), { operationId: 'FoldersService_Lookup', request: { params: { query: { take: 1 } } } });
	assert.equal(DEFINITION_ID, 'Delinea Secret Server');
});

test('lookups send typed query values and trimmed text', () => {
	const { operationId, request } = buildRequest('secrets', '  web01 ');
	assert.equal(operationId, 'SecretsService_SearchSecretLookup');
	assert.deepEqual(request.params.query, { take: PAGE_SIZE, 'filter.searchText': 'web01' });
	assert.equal(typeof request.params.query.take, 'number');
	assert.deepEqual(buildRequest('folders', '').request.params.query, { take: PAGE_SIZE });
});

test('bad input is refused', () => {
	assert.throws(() => buildRequest('secrets', 'x'.repeat(101)), /limited/);
	assert.throws(() => buildRequest('values'), /Unknown/);
});

test('reads a good lookup reply', () => {
	const result = readResponse({ resources: [{ status_code: 200, response_body: { records: [{ id: 10, value: '<b>web01</b>' }], total: 3 } }] });
	assert.equal(result.ok, true);
	assert.deepEqual(result.rows, [{ id: '10', name: '<b>web01</b>' }]);
	assert.equal(result.message, 'Showing 1 of 3.');
});

test('explains failures in plain words', () => {
	assert.match(readResponse({ resources: [{ status_code: 401, response_body: { message: 'Authentication failed or expired token.' } }] }).message, /Sign-in failed.*expired token/);
	assert.match(readResponse({ resources: [{ status_code: 403, response_body: {} }] }).message, /permission/);
	assert.match(readResponse({ errors: [{ code: 404, message: 'x' }] }).message, /vault host/);
	assert.equal(readResponse(null).ok, false);
	assert.equal(readResponse({ errors: [{ message: 'boom' }] }).message, 'boom');
	assert.equal(describeStatus(200), '');
});
