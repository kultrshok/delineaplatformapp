// Pure logic for the Delinea console page: builds API integration requests and reads responses.
// No DOM and no network here, so it runs under node --test with fake responses.

export const DEFINITION_ID = 'Delinea Secret Server';
export const MAX_SEARCH = 100;
export const PAGE_SIZE = 25;

const KINDS = {
	check: { operationId: 'FoldersService_Lookup', search: false },
	secrets: { operationId: 'SecretsService_SearchSecretLookup', search: true },
	folders: { operationId: 'FoldersService_Lookup', search: true },
};

export function buildRequest(kind, text = '') {
	const spec = KINDS[kind];
	if (!spec) {
		throw new Error(`Unknown lookup: ${kind}`);
	}
	const query = { take: spec.search ? PAGE_SIZE : 1 };
	if (spec.search) {
		const search = String(text ?? '').trim();
		if (search.length > MAX_SEARCH) {
			throw new Error(`Search text is limited to ${MAX_SEARCH} characters.`);
		}
		if (search) {
			query['filter.searchText'] = search;
		}
	}
	return { operationId: spec.operationId, request: { params: { query } } };
}

export function describeStatus(status) {
	if (status === 401) {
		return 'Sign-in failed. Check the client ID, secret, Platform host and the xpmheadless scope in the app settings.';
	}
	if (status === 403) {
		return 'Signed in, but the service user lacks the Secret Server permission for this.';
	}
	if (status === 404) {
		return 'Not found. Check the vault host in the app settings.';
	}
	if (status >= 500) {
		return `The vault returned an error (HTTP ${status}). Try again later.`;
	}
	if (status >= 400) {
		return `The request was refused (HTTP ${status}).`;
	}
	return '';
}

// foundry-js wraps the vendor reply: { errors: [...], resources: [{ status_code, response_body }] }
export function readResponse(response) {
	if (!response || typeof response !== 'object') {
		return { ok: false, status: 0, rows: [], message: 'No response from Falcon.' };
	}
	if (Array.isArray(response.errors) && response.errors.length > 0) {
		const first = response.errors[0] || {};
		const status = Number.isInteger(first.code) ? first.code : 0;
		return { ok: false, status, rows: [], message: describeStatus(status) || String(first.message || 'The request failed.').slice(0, 300) };
	}
	const resource = Array.isArray(response.resources) ? response.resources[0] : undefined;
	const status = Number.isInteger(resource?.status_code) ? resource.status_code : 0;
	const body = resource?.response_body;
	if (status < 200 || status >= 300) {
		const vendor = body && typeof body === 'object' && typeof body.message === 'string' ? ` ${body.message.slice(0, 200)}` : '';
		return { ok: false, status, rows: [], message: (describeStatus(status) || 'The request failed.') + vendor };
	}
	const records = body && Array.isArray(body.records) ? body.records : [];
	const rows = records.slice(0, 500).map((r) => ({ id: String(r?.id ?? ''), name: String(r?.value ?? r?.name ?? '') }));
	const total = Number.isInteger(body?.total) ? body.total : rows.length;
	return { ok: true, status, rows, message: total > rows.length ? `Showing ${rows.length} of ${total}.` : `${rows.length} found.` };
}
