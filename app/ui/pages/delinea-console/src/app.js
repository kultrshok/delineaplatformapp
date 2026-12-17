// Delinea console page: connection check and name lookups through the app's API integration.
// Values of secrets are never requested or shown.
import FalconApi from './vendor/foundry-js.js';
import { DEFINITION_ID, buildRequest, readResponse } from './view.js';

const falcon = new FalconApi();
const el = (id) => document.getElementById(id);

function setBusy(busy) {
	for (const button of document.querySelectorAll('button')) {
		button.disabled = busy;
	}
	el('status').setAttribute('aria-busy', String(busy));
}

function showMessage(text, isError) {
	const status = el('status');
	status.textContent = text;
	status.className = isError ? 'status error' : 'status';
}

function showRows(rows) {
	const body = el('results-body');
	body.replaceChildren();
	for (const row of rows) {
		const tr = document.createElement('tr');
		for (const value of [row.id, row.name]) {
			const td = document.createElement('td');
			td.textContent = value;
			tr.append(td);
		}
		body.append(tr);
	}
	el('results').hidden = rows.length === 0;
}

async function run(kind, text) {
	setBusy(true);
	showRows([]);
	showMessage('Working...', false);
	try {
		const { operationId, request } = buildRequest(kind, text);
		const response = await falcon.apiIntegration({ definitionId: DEFINITION_ID, operationId }).execute({ request });
		const result = readResponse(response);
		if (kind === 'check') {
			showMessage(result.ok ? 'Connected: signed in through the Delinea Platform and reached the vault.' : result.message, !result.ok);
		} else {
			showMessage(result.message, !result.ok);
			showRows(result.rows);
		}
	} catch (error) {
		console.error('Delinea console:', error);
		showMessage(`Something went wrong: ${error?.message || error}`, true);
	} finally {
		setBusy(false);
	}
}

function applyTheme() {
	const theme = falcon.data?.theme;
	document.documentElement.classList.toggle('theme-dark', theme === 'theme-dark');
	document.documentElement.classList.toggle('theme-light', theme === 'theme-light');
}

async function start() {
	try {
		await falcon.connect();
		applyTheme();
		falcon.events?.on?.('data', applyTheme);
	} catch (error) {
		console.error('Delinea console: could not connect to Falcon', error);
		showMessage('Could not connect to the Falcon console. Reload the page.', true);
		return;
	}
	el('check').addEventListener('click', () => run('check'));
	el('lookup-form').addEventListener('submit', (event) => {
		event.preventDefault();
		run(el('kind').value === 'folders' ? 'folders' : 'secrets', el('search').value);
	});
	showMessage('Ready.', false);
}

window.addEventListener('unhandledrejection', (event) => console.error('Delinea console:', event.reason));
start();
