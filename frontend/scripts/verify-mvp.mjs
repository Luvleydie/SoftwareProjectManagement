/** Real browser/API/persistence test with an isolated DB and mocked AI provider. */
import { chromium } from '@playwright/test';
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { existsSync } from 'node:fs';
import { mkdir, open, readFile, rm, writeFile } from 'node:fs/promises';
import net from 'node:net';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { randomUUID } from 'node:crypto';

const root = fileURLToPath(new URL('../../', import.meta.url));
const out = path.join(root, 'tmp');
const database = path.join(out, `mvp-browser-${randomUUID()}.db`);
const children = [];
const logs = [];
const checks = [];
const errors = [];
const accountEmail = 'qa-mvp@example.com';
const accountPassword = 'SoloPruebaLocal123!';
let browser;
let page;
let importedDocument;
let simulatingChatOutage = false;
const delay = ms => new Promise(resolve => setTimeout(resolve, ms));

async function availablePort() {
  return new Promise((resolve, reject) => {
    const server = net.createServer();
    server.once('error', reject);
    server.listen(0, '127.0.0.1', () => {
      const { port } = server.address();
      server.close(() => resolve(port));
    });
  });
}

async function launch(name, executable, args, cwd, env = {}) {
  const log = await open(path.join(out, `mvp-${name}.log`), 'w');
  logs.push(log);
  const child = spawn(executable, args, { cwd, windowsHide: true, env: { ...process.env, ...env }, stdio: ['ignore', log.fd, log.fd] });
  children.push(child);
  child.on('error', error => errors.push(`${name}: ${error.message}`));
  return child;
}

async function waitHttp(url, child) {
  for (let attempt = 0; attempt < 60; attempt++) {
    if (child.exitCode !== null) throw new Error(`Test server exited (${child.exitCode}); inspect tmp/mvp-*.log`);
    try { const result = await fetch(url, { signal: AbortSignal.timeout(1000) }); if (result.ok) return result; } catch {}
    await delay(250);
  }
  throw new Error(`Test server did not respond: ${url}`);
}

async function check(name, action) {
  await action();
  checks.push({ name, status: 'passed' });
  console.log(`PASS ${name}`);
}

async function go(name) {
  const menu = page.getByRole('button', { name: 'Menú', exact: true });
  if (await menu.isVisible() && await menu.getAttribute('aria-expanded') === 'false') await menu.click();
  await page.locator('.sidebar').getByRole('button', { name, exact: true }).click();
  await page.getByRole('heading', { name, exact: true, level: 1 }).waitFor();
}

async function verifySeriesImage(selector) {
  const image = page.locator(selector);
  await image.waitFor({ state: 'visible' });
  await image.evaluate(element => element.decode());
}

async function reopenSavedRisk(workspace) {
  const samples = workspace.consultations.filter(turn => turn.is_demo_script && turn.risk_findings?.length);
  assert.ok(new Set(samples.map(turn => turn.conversation_id)).size >= 2);
  const transmissions = [];
  const track = request => {
    if (request.method() === 'POST' && request.url().endsWith('/api/consultations')) transmissions.push(request.url());
  };
  page.on('request', track);
  try {
    await go('Historial');
    await page.getByLabel('Tipo de actividad').selectOption('risk');
    const rows = page.locator('.activity-list li');
    const example = samples[0];
    if (example.case_id) await page.getByLabel('Expediente', { exact: true }).selectOption(example.case_id);
    const firstTurn = samples.filter(t => t.conversation_id === example.conversation_id)
      .sort((a, b) => a.created_at.localeCompare(b.created_at))[0];
    const row = rows.filter({ hasText: firstTurn.question }).first();
    await row.getByRole('button', { name: 'Abrir chat' }).click();
    await page.getByRole('heading', { name: 'Chat', exact: true, level: 1 }).waitFor();
    const transcript = page.getByRole('log', { name: 'Mensajes del chat' });
    await transcript.getByText(example.question, { exact: true }).waitFor();
    await transcript.getByRole('heading', { name: example.risk_findings[0].title }).waitFor();
    await transcript.getByText(example.risk_findings[0].mitigation, { exact: true }).waitFor();
    assert.equal(await page.getByRole('radio', { name: 'Revisar riesgos' }).isChecked(), true);
    assert.equal(await page.getByRole('checkbox', { name: /Autorizo enviar/ }).isChecked(), false);
    assert.deepEqual(transmissions, [], 'Reabrir un ejemplo no debe crear ni enviar una consulta');
  } finally {
    page.off('request', track);
  }
}

const screenshotStyle = '.toast { visibility: hidden !important; }';

async function screenshot(filename, fullPage = true) {
  // Full-page captures otherwise include fixed off-screen controls at the old
  // scroll offset, although those controls are not visible to the user.
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({ path: path.join(out, filename), fullPage, style: screenshotStyle });
}

async function saveProfile(name = 'Ana López García') {
  await go('Mi perfil');
  await page.getByLabel('Nombre completo del titular', { exact: true }).fill(name);
  await page.getByRole('textbox', { name: /^CURP\b/ }).fill('LOGA900101MDFPRN09');
  await page.getByLabel('Fecha de nacimiento', { exact: true }).fill('1990-01-01');
  await page.getByLabel('Domicilio', { exact: false }).fill('Calle Uno 23');
  await page.getByLabel('Estado', { exact: true }).fill('Durango');
  await page.getByRole('button', { name: 'Guardar perfil', exact: true }).click();
  await page.getByText('Perfil guardado. Las comparaciones de tus documentos se actualizaron.', { exact: true }).waitFor();
}

try {
  await mkdir(out, { recursive: true });
  const [apiPort, webPort] = await Promise.all([availablePort(), availablePort()]);
  const apiBase = 'http://127.0.0.1:' + apiPort;
  const webBase = 'http://127.0.0.1:' + webPort;
  const python = path.join(root, 'backend', '.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python');
  const api = await launch('api', python, [path.join(root, 'backend/tests/browser_fixture.py'), '--database', database, '--port', String(apiPort), '--origin', webBase], path.join(root, 'backend'), { OPENAI_API_KEY: '', JURIDIA_AI_PROVIDER: 'openai' });
  const health = await (await waitHttp(apiBase + '/api/health', api)).json();
  assert.equal(health.ai.model, 'prueba-mock-sin-red', 'Refusing to test against a non-fixture server.');
  const web = await launch('web', process.execPath, ['--input-type=module', '-e',
    `import { createServer } from 'vite';
     const server = await createServer({ server: { host: '127.0.0.1', port: ${webPort}, strictPort: true, proxy: { '/api': '${apiBase}' } } });
     await server.listen();`], path.join(root, 'frontend'), { VITE_DATA_MODE: 'api', OPENAI_API_KEY: '' });
  await waitHttp(webBase + '/', web);
  const edge = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe';
  browser = await chromium.launch({ headless: true, ...(process.platform === 'win32' && existsSync(edge) ? { executablePath: edge } : {}) });
  page = await browser.newPage({ viewport: { width: 1440, height: 1080 } });
  page.setDefaultTimeout(12000);
  page.on('pageerror', error => errors.push(error.message));
  page.on('console', message => {
    const expectedOutage = simulatingChatOutage && message.location().url === webBase + '/api/consultations' && message.text().includes('503');
    if (message.type() === 'error' && !expectedOutage && !/401|favicon/.test(message.text())) errors.push(message.text());
  });

  await check('Abrir, cambiar y retomar los perfiles precargados', async () => {
    await page.goto(webBase + '/');
    await page.getByRole('button', { name: 'Explorar perfiles de práctica' }).click();
    const cards = page.locator('.practice-choices button');
    await cards.first().waitFor();
    const names = await cards.locator('strong').allTextContents();
    assert.equal(names.length, 3);
    await screenshot('mvp-perfiles-de-practica.png', false);
    const casesByProfile = new Map();
    for (const name of [...names, names[0]]) {
      await cards.filter({ hasText: name }).click();
      await page.locator('.chat-message.assistant').getByText('Respuesta de ejemplo', { exact: true }).first().waitFor();
      assert.equal(await page.locator('.profile strong').innerText(), name);
      const workspace = await (await page.request.get(webBase + '/api/workspace')).json();
      for (const kind of ['cases', 'documents', 'drafts', 'consultations']) assert.ok(workspace[kind].length > 0, name + ' / ' + kind);
      const ids = workspace.cases.map(c => c.id).sort();
      if (casesByProfile.has(name)) assert.deepEqual(ids, casesByProfile.get(name));
      else {
        assert.ok([...casesByProfile.values()].flat().every(id => !ids.includes(id)));
        casesByProfile.set(name, ids);
        await go('Documentos');
        await page.locator('.document-register').getByText(workspace.documents[0].name, { exact: true }).first().waitFor();
        await go('Borradores');
        await page.getByRole('heading', { name: workspace.drafts[0].title, exact: true }).waitFor();
        await reopenSavedRisk(workspace);
      }
      await go('Expedientes');
      await page.getByRole('heading', { name: workspace.cases[0].name, exact: true }).waitFor();
      await page.getByRole('button', { name: 'Cambiar de perfil', exact: true }).click();
      await page.getByRole('heading', { name: 'Perfiles de práctica' }).waitFor();
    }
    await page.getByRole('button', { name: 'Volver al acceso' }).click();
    await page.getByRole('heading', { name: 'Iniciar sesión' }).waitFor();
  });
  await check('Registro real y sesión con persistencia', async () => {
    await page.goto(webBase + '/', { waitUntil: 'networkidle' });
    assert.equal(await page.title(), 'Better Call Saul');
    await verifySeriesImage('.auth-story .saul-brand');
    await verifySeriesImage('.auth-photo');
    await screenshot('mvp-login.png');
    await page.setViewportSize({ width: 390, height: 844 });
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1), 'Horizontal overflow on login mobile');
    await screenshot('mvp-login-mobile.png');
    await page.setViewportSize({ width: 1440, height: 1080 });
    await page.getByRole('button', { name: '¿Primera vez? Crea una cuenta', exact: true }).click();
    await page.getByLabel('Nombre', { exact: true }).fill('Ana QA');
    await page.getByLabel('Correo electrónico', { exact: true }).fill(accountEmail);
    await page.getByLabel('Contraseña', { exact: true }).fill(accountPassword);
    await page.getByRole('button', { name: 'Crear cuenta', exact: true }).click();
    await page.getByRole('heading', { name: 'Chat', exact: true, level: 1 }).waitFor();
    await verifySeriesImage('.library-intro img');
    await screenshot('mvp-chat-welcome.png');
  });

  await check('Acceso con las credenciales visibles tras el autocompletado', async () => {
    await page.getByRole('button', { name: 'Configuración', exact: true }).click();
    await page.getByRole('button', { name: 'Cerrar sesión', exact: true }).click();
    const email = page.getByLabel('Correo electrónico', { exact: true });
    const password = page.getByLabel('Contraseña', { exact: true });
    await email.fill('otra-cuenta@example.com');
    await password.fill('clave-anterior');
    // Some password managers replace both native values without sending input events.
    await email.evaluate((input, saved) => { input.value = saved; }, accountEmail);
    await password.evaluate((input, saved) => { input.value = saved; }, accountPassword);
    const login = page.waitForResponse(r => r.url() === webBase + '/api/auth/login' && r.request().method() === 'POST');
    await page.getByRole('button', { name: 'Entrar a mi espacio', exact: true }).click();
    assert.equal((await login).status(), 200, 'El formulario debe enviar las credenciales autocompletadas.');
    await page.getByRole('heading', { name: 'Chat', exact: true, level: 1 }).waitFor();
  });

  await check('Una cuenta personal recupera sus chats de riesgo de ejemplo', async () => {
    const workspace = await (await page.request.get(webBase + '/api/workspace')).json();
    assert.equal(workspace.cases.length, 0);
    await reopenSavedRisk(workspace);
  });

  await check('Borradores permite crear el primer expediente desde la portada', async () => {
    await go('Borradores');
    await verifySeriesImage('.draft-keyart img');
    await page.evaluate(() => document.fonts.ready);
    await screenshot('mvp-draft-cover.png', false);
    await page.setViewportSize({ width: 375, height: 812 });
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
    await screenshot('mvp-draft-cover-mobile.png');
    await page.getByRole('button', { name: 'Crear expediente', exact: true }).click();
    const form = page.getByRole('dialog', { name: 'Nuevo expediente' });
    await form.getByLabel('Nombre del expediente', { exact: true }).waitFor();
    await form.getByRole('button', { name: 'Cerrar ventana' }).click();
    await page.setViewportSize({ width: 1440, height: 1080 });
  });
  await check('Guardar perfil con datos del titular', async () => { await saveProfile(); await screenshot('mvp-profile.png'); });
  await check('Documentos permite abrir el primer expediente y recibir una foto por arrastre', async () => {
    await go('Documentos');
    await page.getByRole('button', { name: 'Crear expediente', exact: true }).click();
    const form = page.getByRole('dialog', { name: 'Nuevo expediente' });
    await form.getByLabel('Nombre del expediente').fill('Archivo inicial');
    await form.getByLabel('Estado o región').fill('Durango');
    await form.getByLabel('Municipio o localidad').fill('Durango');
    await form.getByLabel('Fecha de referencia').fill('2026-12-08');
    assert.equal(await form.getByLabel('Materia', { exact: true }).inputValue(), 'Consulta documental');
    await form.getByRole('button', { name: 'Guardar expediente' }).click();
    await form.waitFor({ state: 'hidden' });
    assert.equal(await page.getByLabel('Expediente para el documento').locator('option:checked').innerText(), 'Archivo inicial');
    const scans = [];
    const track = request => { if (request.url().endsWith('/documents/scan')) scans.push(request.url()); };
    page.on('request', track);
    await page.locator('.upload-panel').evaluate(async target => {
      const canvas = document.createElement('canvas');
      const blob = await new Promise(resolve => canvas.toBlob(resolve, 'image/png'));
      const drop = new DataTransfer();
      drop.items.add(new File([blob], 'foto-arrastrada.png', { type: 'image/png' }));
      target.dispatchEvent(new DragEvent('drop', { bubbles: true, cancelable: true, dataTransfer: drop }));
    });
    const review = page.getByRole('dialog', { name: 'Fotografiar y revisar documento' });
    await review.getByRole('img', { name: /Vista previa/ }).waitFor();
    assert.equal(await review.getByLabel('Nombre del documento').inputValue(), 'foto-arrastrada.png');
    assert.equal(await review.getByRole('button', { name: 'Guardar y analizar foto' }).isEnabled(), false);
    await review.getByRole('button', { name: 'Cerrar ventana' }).click();
    page.off('request', track);
    assert.equal(scans.length, 0);
  });
  await check('Crear trámite CURP y mostrar requisitos', async () => {
    await go('Trámites');
    await verifySeriesImage('.saul-intro img');
    await page.locator('.procedure-card').filter({ hasText: 'PROFECO' }).getByRole('button', { name: 'Preparar este trámite' }).click();
    assert.equal(await page.getByLabel('Materia', { exact: true }).inputValue(), 'Derechos del consumidor');
    await page.getByRole('dialog').getByRole('button', { name: 'Cerrar ventana' }).click();
    await page.getByRole('button', { name: 'Preparar este trámite', exact: true }).first().click();
    await page.getByLabel('Nombre del expediente', { exact: true }).fill('Corrección CURP · prueba');
    await page.getByLabel('Estado o región', { exact: true }).fill('Durango');
    await page.getByLabel('Municipio o localidad', { exact: true }).fill('Durango');
    await page.getByLabel('Fecha de referencia', { exact: true }).fill('2026-11-22');
    await page.getByRole('button', { name: 'Guardar expediente', exact: true }).click();
    await page.getByRole('dialog').waitFor({ state: 'hidden' });
    await page.getByRole('heading', { name: /Identificación oficial vigente con fotografía/ }).waitFor();
    assert.equal(await page.locator('.checklist-item').count(), 3);
    await page.locator('.procedure-grid').screenshot({ path: path.join(out, 'manual-catalog.png') });
    await page.locator('.checklist-items').screenshot({ path: path.join(out, 'manual-checklist.png'), style: screenshotStyle });
  });

  await check('Pendientes privados con fecha, persistencia y estado', async () => {
    const panel = page.getByRole('region', { name: 'Pendientes del expediente' });
    await panel.getByRole('button', { name: 'Añadir pendiente', exact: true }).click();
    await panel.getByLabel('Pendiente', { exact: true }).fill('Reunir comprobante de domicilio');
    await panel.getByLabel('Fecha prevista', { exact: true }).fill('2026-12-03');
    await panel.getByLabel('Notas opcionales', { exact: true }).fill('Revisar que se vea la dirección completa.');
    await panel.getByRole('button', { name: 'Guardar pendiente', exact: true }).click();
    await panel.getByText('Reunir comprobante de domicilio', { exact: true }).waitFor();
    await panel.getByRole('button', { name: 'Completar Reunir comprobante de domicilio', exact: true }).click();
    await panel.getByLabel('Mostrar completados (1)', { exact: true }).check();
    await panel.getByRole('button', { name: 'Reabrir Reunir comprobante de domicilio', exact: true }).click();
    await page.reload({ waitUntil: 'networkidle' });
    await panel.getByRole('button', { name: 'Completar Reunir comprobante de domicilio', exact: true }).waitFor();
    await panel.screenshot({ path: path.join(out, 'mvp-tasks.png') });
  });

  await check('Cámara, vista previa, consentimiento y foto persistida', async () => {
    const fixture = await browser.newPage({ viewport: { width: 760, height: 480 } });
    await fixture.setContent('<html lang="es"><body style="margin:0;padding:36px;background:#edf6f0;font:22px Arial;color:#173d29"><h1>DOCUMENTO DE PRUEBA</h1><p>Identificación sintética · NO VÁLIDA</p><p>Ana López García</p><p>CURP: LOGA900101MDFPRN09</p><p>Nacimiento: 1990-01-01 · Vigencia: 2099</p></body></html>');
    const syntheticPhoto = await fixture.screenshot();
    await fixture.close();
    const row = page.locator('.checklist-item').filter({ has: page.getByRole('heading', { name: /Identificación oficial vigente/ }) });
    await row.getByRole('button', { name: 'Añadir foto', exact: true }).click();
    const dialog = page.getByRole('dialog', { name: 'Fotografiar y revisar documento', exact: true });
    const camera = dialog.getByLabel('Tomar foto del documento', { exact: true });
    assert.equal(await camera.getAttribute('capture'), 'environment');
    await camera.setInputFiles({ name: 'identificacion-prueba.png', mimeType: 'image/png', buffer: syntheticPhoto });
    await dialog.getByRole('img', { name: 'Vista previa del documento que se enviará' }).waitFor();
    await dialog.screenshot({ path: path.join(out, 'mvp-photo-upload.png') });
    assert.equal(await dialog.getByRole('button', { name: 'Guardar y analizar foto' }).isEnabled(), false);
    await dialog.getByRole('checkbox').check();
    // The scan succeeds, but the next workspace response is incomplete.
    await page.route('**/api/workspace', route => route.fulfill({ status: 200, contentType: 'application/json', body: '' }), { times: 1 });
    let scanRequests = 0;
    const countScans = request => { if (request.url().endsWith('/api/documents/scan')) scanRequests++; };
    page.on('request', countScans);
    const response = page.waitForResponse(r => r.url().endsWith('/api/documents/scan') && r.request().method() === 'POST');
    await dialog.getByRole('button', { name: 'Guardar y analizar foto', exact: true }).click();
    const saved = await response;
    assert.equal(saved.status(), 201, await saved.text());
    const document = await saved.json();
    assert.equal(document.generation.provider, 'test-fixture');
    assert.equal(document.review.status, 'observed');
    await dialog.waitFor({ state: 'hidden' });
    const recovery = page.getByRole('dialog', { name: 'Foto guardada', exact: true });
    await recovery.locator('.stamp-clear').waitFor();
    await recovery.getByRole('button', { name: 'Volver a cargar la lista' }).click();
    await recovery.waitFor({ state: 'hidden' });
    page.off('request', countScans);
    assert.equal(scanRequests, 1, 'Recargar la lista volvió a enviar la imagen a la IA.');
    await page.locator('.photo-receipt .stamp-clear[data-fresh="true"]').waitFor();
    await row.getByText('Sin diferencias detectadas', { exact: true }).waitFor();
    await row.getByRole('button', { name: 'identificacion-prueba.png', exact: true }).click();
    await page.getByText('Lectura simulada exclusivamente para pruebas de interfaz.', { exact: true }).waitFor();
    assert.ok(await page.getByRole('img', { name: 'Foto guardada: identificacion-prueba.png' }).evaluate(async img => {
      await img.decode(); return img.naturalWidth > 0;
    }));
    await page.getByRole('button', { name: 'Cerrar ventana', exact: true }).click();
  });

  await check('Recargar conserva documento, perfil y expediente', async () => {
    await page.reload({ waitUntil: 'networkidle' });
    await page.getByRole('button', { name: 'identificacion-prueba.png', exact: true }).waitFor();
    await go('Mi perfil');
    assert.equal(await page.getByLabel('Nombre completo del titular', { exact: true }).inputValue(), 'Ana López García');
  });

  await check('Cambio de perfil muestra alerta de discrepancia', async () => {
    await saveProfile('Beatriz López García');
    await go('Trámites');
    await page.getByRole('button', { name: 'identificacion-prueba.png', exact: true }).click();
    await page.getByText('El nombre leído no coincide con Mi perfil. Revisa ambos datos antes de presentar el trámite.', { exact: true }).waitFor();
    await screenshot('mvp-document-review.png', false);
    await page.getByRole('dialog').screenshot({ path: path.join(out, 'manual-review.png') });
    await page.getByRole('button', { name: 'Cerrar ventana', exact: true }).click();
    await saveProfile();
  });

  await check('Historial privado y fuentes oficiales', async () => {
    await go('Historial');
    await page.getByText('Documento guardado.', { exact: true }).waitFor();
    assert.ok(await page.locator('.activity-list li').count() >= 5);
    await screenshot('mvp-history.png');
    await page.locator('.activity-list').screenshot({
      path: path.join(out, 'manual-history.png'),
      style: '.activity-list li:nth-child(n+4) { display: none; }',
    });
    await go('Fuentes jurídicas');
    await page.getByRole('link', { name: 'Consultar fuente oficial' }).first().waitFor();
    const links = await page.locator('.source-list a').evaluateAll(elements => elements.map(element => element.href));
    assert.equal(links.length, 4);
    assert.ok(links.some(url => url.endsWith('LFPC.pdf#page=3')), 'Falta la fuente de precios y cargos');
    assert.ok(links.every(url => new URL(url).hostname === 'www.diputados.gob.mx'));
    await screenshot('mvp-sources.png');
  });

  await check('Importar PDF real, conservar original y seleccionar su texto para el chat', async () => {
    const fixture = await browser.newPage();
    await fixture.setContent('<html lang="es"><body><h1>CONTRATO SINTETICO DE PRUEBA</h1><p>Este archivo no tiene validez legal.</p><p>El proveedor se compromete a entregar el producto de prueba el 30 de noviembre de 2026.</p><p>Referencia de prueba: PDF-E2E-2026.</p><p style="break-before:page">Copia para archivo del expediente.</p></body></html>');
    const pdf = await fixture.pdf({ format: 'A4' });
    await fixture.close();
    await go('Documentos');
    await page.getByLabel('Expediente para el documento', { exact: true }).selectOption({ label: 'Corrección CURP · prueba' });
    const response = page.waitForResponse(r => r.url().includes('/api/pipeline/ingest?') && r.request().method() === 'POST');
    await page.getByLabel('Seleccionar foto, TXT, PDF o DOCX', { exact: true }).setInputFiles({ name: 'contrato-sintetico.pdf', mimeType: 'application/pdf', buffer: pdf });
    const saved = await response;
    assert.equal(saved.status(), 201, await saved.text());
    importedDocument = (await saved.json()).workspace_document;
    assert.equal(importedDocument.mime_type, 'application/pdf');
    assert.ok(importedDocument.text.includes('PDF-E2E-2026'));
    const dialog = page.getByRole('dialog', { name: 'contrato-sintetico.pdf' });
    await dialog.locator('.document-text').filter({ hasText: 'PDF-E2E-2026' }).waitFor();
    const readerSearch = dialog.getByRole('searchbox', { name: 'Buscar en el documento' });
    await readerSearch.fill('pruéba');
    await dialog.locator('.document-text mark').filter({ hasText: /^prueba$/i }).waitFor();
    await dialog.getByRole('button', { name: 'Coincidencia siguiente' }).click();
    await dialog.getByRole('status').filter({ hasText: /^2 de / }).waitFor();
    await readerSearch.fill('folio-que-no-existe');
    await dialog.getByText('Sin coincidencias', { exact: true }).waitFor();
    await readerSearch.fill('');
    assert.equal(await dialog.getByRole('img').count(), 0);
    assert.equal(await dialog.getByRole('button', { name: 'Volver a escanear' }).count(), 0);
    await dialog.getByRole('button', { name: 'Vista original', exact: true }).click();
    await dialog.getByRole('img', { name: 'Página 1 de contrato-sintetico.pdf' }).evaluate(image => image.decode());
    await dialog.getByText('Página 1 de 2', { exact: true }).waitFor();
    await dialog.getByRole('button', { name: 'Página siguiente' }).click();
    await dialog.getByRole('img', { name: 'Página 2 de contrato-sintetico.pdf' }).evaluate(image => image.decode());
    const zoom = dialog.getByRole('button', { name: 'Ampliar', exact: true });
    await zoom.click();
    assert.equal(await dialog.getByRole('button', { name: 'Ajustar al ancho' }).getAttribute('aria-pressed'), 'true');
    assert.ok(await dialog.getByRole('button', { name: 'Página siguiente' }).isDisabled());
    const download = dialog.getByRole('link', { name: 'Descargar original', exact: true });
    assert.equal(await download.getAttribute('href'), `/api/documents/${importedDocument.id}/file`);
    const original = await page.request.get(`${webBase}/api/documents/${importedDocument.id}/file`);
    assert.equal(original.status(), 200);
    assert.ok(original.headers()['content-type'].startsWith('application/pdf'));
    assert.deepEqual(await original.body(), pdf, 'Original PDF was changed during extraction');
    await dialog.getByRole('button', { name: 'Cerrar', exact: true }).click();
    await page.reload({ waitUntil: 'networkidle' });
    await page.locator('.document-row').filter({ hasText: 'contrato-sintetico.pdf' }).getByText('Texto disponible', { exact: true }).waitFor();
    await check('Preparar búsqueda semántica con consentimiento y conservar el índice', async () => {
      await page.getByLabel('Expediente para el documento', { exact: true }).selectOption({ label: 'Corrección CURP · prueba' });
      const panel = page.locator('.vector-index-panel');
      await panel.getByText('0 de 2 documentos preparados', { exact: true }).waitFor();
      assert.equal(await panel.getByRole('button', { name: 'Preparar búsqueda semántica', exact: true }).isEnabled(), false);
      await panel.getByRole('checkbox').check();
      await panel.getByRole('button', { name: 'Preparar búsqueda semántica', exact: true }).click();
      await panel.getByText('2 de 2 documentos preparados', { exact: true }).waitFor();
      await panel.screenshot({ path: path.join(out, 'manual-vectors.png') });
      await panel.getByRole('button', { name: 'Actualizar estado', exact: true }).click();
      await panel.getByText('2 de 2 documentos preparados', { exact: true }).waitFor();
    });
    await screenshot('mvp-documents.png');
    await go('Chat');
    await page.locator('.chat-context summary').click();
    await page.getByLabel('Expediente de trabajo', { exact: false }).selectOption({ label: 'Corrección CURP · prueba' });
    await page.getByRole('checkbox', { name: 'contrato-sintetico.pdf', exact: true }).check();
  });

  await check('Chat solicita consentimiento y guarda respuesta de prueba', async () => {
    await go('Chat');
    await page.getByLabel('Mensaje', { exact: true }).fill('¿Qué documentos necesito para corregir mi CURP?');
    assert.equal(await page.getByRole('button', { name: 'Enviar', exact: true }).isEnabled(), false);
    await page.getByRole('checkbox', { name: /^Autorizo enviar a OpenAI/ }).check();
    const message = page.getByLabel('Mensaje', { exact: true });
    const originalQuestion = await message.inputValue();
    simulatingChatOutage = true;
    await page.route('**/api/consultations', route => route.fulfill({
      status: 503, json: { detail: 'El proveedor está temporalmente fuera de servicio.' },
    }), { times: 1 });
    await page.getByRole('button', { name: 'Enviar', exact: true }).click();
    await page.getByText(/Tu mensaje está listo para reintentar/).waitFor();
    simulatingChatOutage = false;
    assert.equal(await message.inputValue(), originalQuestion);
    const response = page.waitForResponse(r => r.url().endsWith('/api/consultations') && r.request().method() === 'POST');
    await page.getByRole('button', { name: 'Enviar', exact: true }).click();
    const reply = await response;
    assert.equal(reply.status(), 201, await reply.text());
    assert.ok(reply.request().postDataJSON().document_ids.includes(importedDocument.id));
    const result = await reply.json();
    assert.equal(result.generation.provider, 'test-fixture');
    assert.equal(result.generation.retrieval.method, 'vector');
    await page.getByText(/^Respuesta de prueba automatizada\./).waitFor();
    await screenshot('mvp-chat.png');
    await page.locator('.chat-message.assistant').last().screenshot({ path: path.join(out, 'manual-chat.png') });
    await page.reload({ waitUntil: 'networkidle' });
    await page.getByText(/^Respuesta de prueba automatizada\./).waitFor();
  });

  await check('Borrador editable y recuperación de versiones', async () => {
    await go('Borradores');
    await page.getByRole('button', { name: 'Nuevo borrador', exact: true }).click();
    await page.getByLabel('Método de preparación').selectOption('template');
    await page.getByLabel('Quién escribe y a quién va dirigido').fill('Ana López García y proveedor de ejemplo');
    await page.getByLabel('Hechos y referencias').fill('Documento de prueba para organizar una solicitud de aclaración.');
    await page.getByLabel('Qué quieres pedir').fill('Solicito confirmar el folio 812.');
    await page.getByRole('button', { name: 'Crear borrador', exact: true }).click();
    const dialog = page.getByRole('dialog');
    const editor = dialog.locator('textarea.draft-editor');
    await editor.waitFor();
    const original = await editor.inputValue();
    assert.ok(original.includes('Solicito confirmar el folio 812.'));
    await dialog.getByRole('button', { name: 'Ir al siguiente dato' }).click();
    assert.ok((await editor.evaluate(el => el.value.slice(el.selectionStart, el.selectionEnd))).startsWith('[PENDIENTE:'));
    await editor.fill(original + '\n\nNota de prueba: confirmar el nombre de la autoridad.');
    await dialog.getByRole('button', { name: 'Cerrar ventana', exact: true }).click();
    await dialog.getByRole('button', { name: 'Seguir editando' }).click();
    await dialog.getByRole('button', { name: 'Guardar versión', exact: true }).click();
    await dialog.getByText(/Versión 2 ·/).waitFor();
    await dialog.getByRole('button', { name: 'Historial de versiones', exact: true }).click();
    await dialog.getByRole('button', { name: /^Versión 1/ }).waitFor();
    await dialog.screenshot({ path: path.join(out, 'manual-draft.png') });
    await dialog.getByRole('button', { name: /^Versión 1/ }).click();
    await dialog.getByRole('button', { name: 'Usar este contenido', exact: true }).click();
    assert.equal(await editor.inputValue(), original);
    await dialog.getByRole('button', { name: 'Guardar versión', exact: true }).click();
    await dialog.getByText(/Versión 3 ·/).waitFor();
    await editor.fill(original + '\nFolio de compra: [PENDIENTE: folio de compra]');
    await dialog.getByText('Completar aquí', { exact: true }).click();
    await dialog.getByLabel('Dato pendiente', { exact: true }).selectOption({ label: 'folio de compra' });
    await dialog.getByLabel('Escribe el dato para insertarlo').fill('FOL-014');
    await dialog.getByRole('button', { name: 'Insertar en el escrito' }).click();
    await dialog.getByRole('button', { name: 'Ya comprobé nombres, fechas y folios' }).click();
    assert.ok((await editor.inputValue()).includes('Folio de compra: FOL-014'));
    assert.equal((await editor.inputValue()).includes('[PENDIENTE:'), false);
    assert.equal(await dialog.getByRole('button', { name: 'Añadir a mis documentos' }).isEnabled(), false);
    await dialog.getByRole('button', { name: 'Guardar versión', exact: true }).click();
    await dialog.getByRole('button', { name: 'Añadir a mis documentos' }).click();
    await dialog.getByRole('button', { name: 'Ver copia en Documentos' }).click();
    const copy = page.getByRole('dialog', { name: /v4\.txt$/ });
    await copy.getByText(/Folio de compra: FOL-014/).waitFor();
    await copy.getByRole('button', { name: 'Cerrar ventana', exact: true }).click();
  });

  await check('Escritorio y móvil sin desbordamiento horizontal', async () => {
    await go('Trámites');
    await page.getByRole('button', { name: 'identificacion-prueba.png', exact: true }).waitFor();
    await screenshot('mvp-desktop.png');
    await page.setViewportSize({ width: 390, height: 844 });
    await screenshot('mvp-mobile.png');
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1), 'Horizontal overflow on Trámites mobile');
    await go('Chat');
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1), 'Horizontal overflow on Chat mobile');
    await screenshot('mvp-chat-mobile.png');
    await page.setViewportSize({ width: 320, height: 740 });
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1), 'Horizontal overflow on Chat at 320px');
  });

  await check('Corrección de lectura conservada y citas antiguas descartadas', async () => {
    await page.setViewportSize({ width: 1440, height: 1080 });
    await go('Documentos');
    await page.getByLabel('Filtrar documentos por expediente').selectOption(importedDocument.case_id);
    await page.locator('.document-row').filter({ hasText: importedDocument.name }).getByRole('button', { name: 'Revisar', exact: true }).click();
    const dialog = page.getByRole('dialog', { name: 'contrato-sintetico.pdf' });
    await dialog.getByRole('button', { name: 'Texto del documento', exact: true }).click();
    await dialog.getByRole('button', { name: 'Corregir lectura', exact: true }).click();
    await dialog.getByLabel('Texto leído', { exact: true }).fill('CONTRATO SINTÉTICO DE PRUEBA. Referencia PDF-E2E-2026. Fecha correcta de entrega: 1 de diciembre de 2026.');
    await dialog.getByLabel('Motivo de la corrección', { exact: true }).fill('Ejemplo de corrección de una fecha mal transcrita.');
    await dialog.screenshot({ path: path.join(out, 'mvp-correction-form.png') });
    await dialog.locator('.extraction-editor').screenshot({ path: path.join(out, 'manual-correction.png') });
    await dialog.getByRole('button', { name: 'Guardar corrección', exact: true }).click();
    await dialog.getByText(/Lectura corregida/).waitFor();
    await dialog.getByRole('button', { name: 'Cerrar', exact: true }).click();
    await page.reload({ waitUntil: 'networkidle' });
    await page.getByLabel('Expediente para el documento', { exact: true }).selectOption({ label: 'Corrección CURP · prueba' });
    await page.locator('.vector-index-panel').getByText('1 de 2 documentos preparados', { exact: true }).waitFor();
    const workspace = await (await page.request.get(webBase + '/api/workspace')).json();
    const corrected = workspace.documents.find(d => d.id === importedDocument.id);
    assert.equal(corrected.extraction_revision, 1);
    assert.equal(corrected.original_extraction.text, importedDocument.text);
    assert.deepEqual(workspace.consultations.filter(t => !t.is_demo_script), []);
    assert.ok(workspace.consultations.some(t => t.example_id === 'ticket-tienda' && t.is_demo_script));
    await go('Configuración');
    for (const [label, signature] of [['Abrir manual', '%PDF-'], ['Word', 'PK']]) {
      const url = await page.getByRole('link', { name: label, exact: true }).getAttribute('href');
      const file = await page.request.get(new URL(url, webBase).href);
      assert.equal(file.status(), 200, label);
      assert.equal((await file.body()).subarray(0, signature.length).toString(), signature, label);
    }
    await screenshot('mvp-settings.png');
  });

  let exampleKit;
  let referenceProfile;
  await check('Ejemplos privados sin modificar el perfil ni inventar lecturas', async () => {
    // Deliberately differs from the kit's reference; a fake isolation check using
    // the same name would miss accidental comparisons against the real account.
    await saveProfile('Titular distinto de mi cuenta');
    referenceProfile = await (await page.request.get(webBase + '/api/profile')).json();
    await go('Documentos');
    const archiveFilter = page.getByLabel('Filtrar documentos por expediente');
    const personalDestination = await page.getByLabel('Expediente para el documento').inputValue();
    const personalFilter = await archiveFilter.inputValue();
    await page.getByRole('button', { name: 'Ver fotos de ejemplo' }).click();
    const shelf = page.getByRole('region', { name: 'Documentos de práctica' });
    await shelf.getByRole('button', { name: 'Nombre y CURP diferentes' }).click();
    const preview = page.getByRole('dialog', { name: 'Ver foto de ejemplo' });
    await preview.getByRole('img', { name: 'Foto de ejemplo: Nombre y CURP diferentes' }).evaluate(image => image.decode());
    await preview.getByRole('combobox', { name: 'Foto de práctica' }).selectOption('expired');
    await preview.getByRole('img', { name: 'Foto de ejemplo: Vigencia vencida' }).evaluate(image => image.decode());
    assert.equal(await preview.getByRole('link', { name: 'Descargar foto' }).getAttribute('href'), '/api/examples/photos/expired');
    await preview.getByRole('button', { name: 'Cerrar', exact: true }).click();
    assert.equal(await page.getByLabel('Expediente para el documento').inputValue(), personalDestination);
    assert.equal(await archiveFilter.inputValue(), personalFilter);
    const created = page.waitForResponse(response => response.url().endsWith('/api/examples') && response.request().method() === 'POST');
    await page.getByRole('button', { name: 'Probar con ejemplos', exact: true }).click();
    const response = await created;
    assert.ok([200, 201].includes(response.status()), await response.text());
    exampleKit = await response.json();
    assert.equal(exampleKit.created, true);
    assert.equal(exampleKit.documents.length, 3);
    assert.deepEqual(exampleKit.documents.map(document => document.example.scenario).sort(), ['expired', 'matching', 'mismatch']);
    assert.ok(exampleKit.documents.every(document => !document.scan && !document.generation), 'Examples must start without fabricated AI results');
    assert.deepEqual(await (await page.request.get(webBase + '/api/profile')).json(), referenceProfile, 'Example kit changed the account profile');
    const dialog = page.getByRole('dialog', { name: 'Documentos de práctica', exact: true });
    await dialog.getByRole('heading', { name: 'Datos coincidentes', exact: true }).waitFor();
    assert.equal(await dialog.locator('.example-document-card').count(), 3);
    assert.equal(await dialog.getByRole('button', { name: 'Analizar ejemplos con IA', exact: true }).isEnabled(), false);
    await dialog.screenshot({ path: path.join(out, 'practice-before-analysis.png') });
  });

  await check('IA de prueba señala diferencias y conserva el historial de cada ejemplo', async () => {
    const dialog = page.getByRole('dialog', { name: 'Documentos de práctica', exact: true });
    await dialog.getByRole('checkbox', { name: /^Autorizo enviar estas imágenes de práctica/ }).check();
    await dialog.getByRole('button', { name: 'Analizar ejemplos con IA', exact: true }).click();
    const matching = dialog.locator('.example-document-card').filter({ has: page.getByRole('heading', { name: 'Datos coincidentes', exact: true }) });
    const mismatch = dialog.locator('.example-document-card').filter({ has: page.getByRole('heading', { name: 'Datos diferentes', exact: true }) });
    const expired = dialog.locator('.example-document-card').filter({ has: page.getByRole('heading', { name: 'Vigencia vencida', exact: true }) });
    const matchLabel = 'Coinciden los datos leídos';
    await matching.getByText(matchLabel, { exact: true }).waitFor();
    await mismatch.getByText('Hay observaciones', { exact: true }).waitFor();
    await expired.getByText('Hay observaciones', { exact: true }).waitFor();
    const impression = matching.locator('.review-stamp');
    const pencil = mismatch.locator('.review-stamp');
    await page.emulateMedia({ reducedMotion: 'no-preference' });
    assert.equal(await impression.evaluate(el => getComputedStyle(el).animationName), 'ink-impression');
    assert.equal(await pencil.evaluate(el => getComputedStyle(el, '::after').animationName), 'pencil-line');
    await page.emulateMedia({ reducedMotion: 'reduce' });
    assert.equal(await impression.evaluate(el => getComputedStyle(el).animationName), 'none');
    assert.equal(await pencil.evaluate(el => getComputedStyle(el, '::after').animationName), 'none');
    await page.emulateMedia({ reducedMotion: 'no-preference' });
    const comparison = mismatch.getByRole('table', { name: 'Diferencias encontradas' });
    await comparison.getByRole('cell', { name: 'Beatriz Torres Pérez' }).waitFor();
    await comparison.getByRole('cell', { name: 'Ana López García' }).waitFor();
    await expired.getByText('Venció el 2020-12-31.').waitFor();
    await dialog.screenshot({ path: path.join(out, 'practice-analysis-results.png') });
    for (const [scenario, card] of [['matching', matching], ['mismatch', mismatch], ['expired', expired]]) {
      await card.screenshot({ path: path.join(out, `practice-${scenario}.png`) });
    }
    const workspace = await (await page.request.get(webBase + '/api/workspace')).json();
    const examples = workspace.documents.filter(document => document.case_id === exampleKit.case_id);
    assert.equal(examples.length, 3);
    const byScenario = Object.fromEntries(examples.map(document => [document.example.scenario, document]));
    assert.deepEqual(byScenario.matching.review.issues.filter(issue => issue.severity === 'warning').map(issue => issue.code), ['SCAN_WARNING_0']);
    assert.equal(byScenario.mismatch.review.status, 'needs_review');
    assert.ok(byScenario.mismatch.review.issues.some(issue => issue.code === 'PROFILE_FULL_NAME'));
    assert.ok(byScenario.expired.review.issues.some(issue => issue.code === 'EXPIRED'));
    assert.ok(examples.every(document => document.generation.provider === 'test-fixture'));
    assert.ok(examples.every(document => !document.review.issues.some(issue => issue.code.startsWith('CROSS_'))), 'Independent practice scenarios contaminated one another');
    await matching.getByRole('button', { name: 'Revisar documento', exact: true }).click();
    const matchDialog = page.getByRole('dialog', { name: byScenario.matching.name, exact: true });
    await matchDialog.locator('.stamp-clear[data-fresh="false"]').waitFor();
    await matchDialog.getByText(matchLabel, { exact: true }).waitFor();
    await matchDialog.getByText('La tarjeta indica que es ficticia.', { exact: true }).waitFor();
    await matchDialog.locator('summary').filter({ hasText: 'Historial de revisiones' }).click();
    const snapshot = matchDialog.locator('.review-history-list li').first();
    await snapshot.getByText(matchLabel, { exact: true }).waitFor();
    await snapshot.getByText('La tarjeta indica que es ficticia.', { exact: true }).waitFor();
    await matchDialog.getByRole('button', { name: 'Cerrar ventana', exact: true }).click();
    const reviewPath = `${webBase}/api/documents/${byScenario.mismatch.id}/reviews`;
    let reviews = await (await page.request.get(reviewPath)).json();
    assert.ok(reviews.length > 0);
    assert.ok(reviews.some(entry => entry.review?.issues.some(issue => issue.code === 'PROFILE_FULL_NAME')));
    await mismatch.getByRole('button', { name: 'Revisar documento', exact: true }).click();
    const reviewDialog = page.getByRole('dialog', { name: byScenario.mismatch.name, exact: true });
    await reviewDialog.locator('summary').filter({ hasText: 'Historial de revisiones' }).click();
    await reviewDialog.locator('.review-history-list li').first().waitFor();
    const compared = page.waitForResponse(response => response.url().endsWith(`/api/documents/${byScenario.mismatch.id}/check`) && response.request().method() === 'POST');
    await reviewDialog.getByRole('button', { name: 'Comparar con titular de ejemplo', exact: true }).click();
    assert.equal((await compared).status(), 200);
    await reviewDialog.locator('.stamp-warning[data-fresh="true"]').waitFor();
    await reviewDialog.locator('.review-history-list li').filter({ hasText: 'Comparación de datos' }).waitFor();
    reviews = await (await page.request.get(reviewPath)).json();
    assert.equal(reviews.length, 2);
    assert.deepEqual(reviews.map(entry => entry.action).sort(), ['compare', 'reanalyze']);
    await reviewDialog.screenshot({ path: path.join(out, 'practice-review-history.png') });
    await reviewDialog.locator('.document-review-history').screenshot({ path: path.join(out, 'practice-history-detail.png') });
    await page.reload({ waitUntil: 'networkidle' });
    await go('Documentos');
    const reused = page.waitForResponse(response => response.url().endsWith('/api/examples') && response.request().method() === 'POST');
    await page.getByRole('button', { name: 'Probar con ejemplos', exact: true }).click();
    const secondKit = await (await reused).json();
    assert.equal(secondKit.created, false);
    assert.equal(secondKit.case_id, exampleKit.case_id);
    assert.equal(secondKit.documents.length, 3);
    assert.deepEqual(await (await page.request.get(reviewPath)).json(), reviews, 'Reload changed stored review history');
    assert.deepEqual(await (await page.request.get(webBase + '/api/profile')).json(), referenceProfile);
    await page.getByRole('dialog', { name: 'Documentos de práctica', exact: true }).getByRole('button', { name: 'Cerrar ventana', exact: true }).click();
    await go('Historial');
    await screenshot('practice-account-history.png');
  });

  await check('Archivo por resultado, búsqueda sin acentos y destino de carga coherente', async () => {
    await go('Documentos');
    const archive = page.getByRole('region', { name: 'Archivo de documentos' });
    await archive.getByLabel('Filtrar documentos por expediente').selectOption(exampleKit.case_id);
    assert.equal(await page.getByLabel('Expediente para el documento').inputValue(), exampleKit.case_id);
    const category = text => archive.locator('.review-filters label').filter({ hasText: text });
    await category('Con observaciones').click();
    assert.equal(await archive.locator('.document-row').count(), 2);
    assert.equal(await archive.getByText('Hay observaciones', { exact: true }).count(), 2);
    await archive.getByLabel('Buscar documentos…').fill('mísmatch');
    assert.equal(await archive.locator('.document-row').count(), 1);
    await archive.getByLabel('Limpiar búsqueda').click();
    await category('Sin diferencias').click();
    assert.equal(await archive.locator('.document-row').count(), 1);
    await archive.getByRole('button', { name: 'Revisar', exact: true }).click();
    await page.getByRole('dialog').getByText('Coinciden los datos leídos', { exact: true }).waitFor();
    await page.getByRole('dialog').getByRole('button', { name: 'Cerrar ventana' }).click();
    await category('Por leer').click();
    await archive.getByRole('heading', { name: 'Ningún documento coincide' }).waitFor();
    await archive.getByRole('button', { name: 'Limpiar filtros' }).click();
    await category('Archivos de texto').click();
    await archive.getByText('contrato-sintetico.pdf', { exact: true }).waitFor();
    await category('Todos').click();
    await archive.getByLabel('Filtrar documentos por expediente').selectOption(exampleKit.case_id);
    await page.getByLabel('Expediente para el documento').selectOption({ label: 'Archivo inicial' });
    assert.equal(await archive.getByLabel('Filtrar documentos por expediente').locator('option:checked').innerText(), 'Archivo inicial');
    await archive.getByLabel('Filtrar documentos por expediente').selectOption(exampleKit.case_id);
    await category('Con observaciones').click();
    await archive.screenshot({ path: path.join(out, 'mvp-archivo-observaciones.png') });
    await page.setViewportSize({ width: 320, height: 780 });
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), 'El archivo se desborda en móvil');
    await page.setViewportSize({ width: 1440, height: 1080 });
  });
  await check('Adjuntar un archivo al chat y conservarlo en su expediente', async () => {
    await go('Chat');
    await page.getByRole('button', { name: 'Nuevo chat', exact: true }).click();
    const context = page.locator('details.chat-context');
    if (!await context.evaluate(el => el.open)) await context.locator('summary').click();
    await page.getByLabel('Expediente de trabajo').selectOption(exampleKit.case_id);
    const uploaded = page.waitForResponse(response => response.url().includes('/documents/upload?') && response.request().method() === 'POST');
    await page.getByLabel('Adjuntar archivo al chat').setInputFiles({
      name: 'anexo-prueba.txt', mimeType: 'text/plain', buffer: Buffer.from('Anexo de práctica con el folio ABC-124.'),
    });
    assert.equal((await uploaded).status(), 201);
    await page.getByRole('checkbox', { name: 'anexo-prueba.txt' }).waitFor();
    assert.equal(await page.getByRole('checkbox', { name: 'anexo-prueba.txt' }).isChecked(), true);
    assert.equal(await page.getByRole('checkbox', { name: /Autorizo enviar/ }).isChecked(), false);
  });
  await check('Volver al chat conserva el borrador, su expediente y un envío en curso', async () => {
    const prompt = '¿Qué folio aparece en el anexo seleccionado?';
    const message = page.getByLabel('Mensaje', { exact: true });
    await message.fill(prompt);
    await go('Expedientes');
    const skip = page.getByRole('link', { name: 'Saltar al contenido' });
    await skip.focus();
    await skip.press('Enter');
    assert.equal(new URL(page.url()).hash, '#expedientes');
    assert.equal(await page.evaluate(() => document.activeElement?.textContent), 'Expedientes');
    await page.goBack();
    await message.waitFor();
    assert.equal(await message.inputValue(), prompt);
    assert.equal(await page.getByLabel('Expediente de trabajo').inputValue(), exampleKit.case_id);
    assert.equal(await page.getByRole('checkbox', { name: 'anexo-prueba.txt' }).isChecked(), true);
    await page.getByRole('checkbox', { name: /Autorizo enviar/ }).check();
    let resume;
    const gate = new Promise(resolve => { resume = resolve; });
    let sends = 0;
    const hold = async route => { sends++; await gate; await route.continue(); };
    await page.route('**/api/consultations', hold);
    try {
      const posted = page.waitForRequest(r => r.url().endsWith('/api/consultations') && r.method() === 'POST');
      await page.getByRole('button', { name: 'Enviar', exact: true }).click();
      assert.equal((await posted).postDataJSON().case_id, exampleKit.case_id);
      await go('Documentos');
      await page.goBack();
      await message.waitFor();
      assert.ok(await message.isDisabled());
      const reply = page.waitForResponse(r => r.url().endsWith('/api/consultations') && r.request().method() === 'POST');
      resume();
      assert.equal((await reply).status(), 201);
      await page.locator('.chat-message.assistant').last().waitFor();
      assert.equal(sends, 1);
    } finally { resume(); await page.unroute('**/api/consultations', hold); }
  });
  await check('Revisar un riesgo, comprobar su fundamento y recuperarlo al volver al chat', async () => {
    await go('Chat');
    await page.getByRole('button', { name: 'Nuevo chat', exact: true }).click();
    await page.getByRole('radio', { name: 'Revisar riesgos' }).check();
    const context = page.locator('details.chat-context');
    if (!await context.evaluate(el => el.open)) await context.locator('summary').click();
    await page.getByLabel('Expediente de trabajo').selectOption(exampleKit.case_id);
    await page.getByRole('checkbox', { name: 'anexo-prueba.txt' }).check();
    await page.getByLabel('Mensaje', { exact: true }).fill('Borrador privado que no forma parte del ejemplo.');
    const response = page.waitForResponse(r => r.url().endsWith('/api/consultations') && r.request().method() === 'POST');
    await page.getByRole('button', { name: /Me cobraron más que el precio/ }).click();
    const sent = await response;
    assert.equal(sent.status(), 201);
    assert.equal(sent.request().postDataJSON().example_id, 'precio-anunciado');
    assert.equal(sent.request().postDataJSON().consent, true);
    assert.equal(sent.request().postDataJSON().case_id, null);
    assert.deepEqual(sent.request().postDataJSON().document_ids, []);
    assert.ok(!sent.request().postDataJSON().question.includes('Borrador privado'));
    assert.equal(await page.getByRole('checkbox', { name: /Autorizo enviar/ }).isChecked(), false);
    const finding = page.getByRole('region', { name: 'El precio del ticket', exact: true });
    await finding.getByText('Posible incumplimiento', { exact: true }).waitFor();
    await finding.getByText('Riesgo medio', { exact: true }).waitFor();
    await finding.getByText('Qué hacer', { exact: true }).waitFor();
    assert.match(await finding.getByRole('link').getAttribute('href'), /diputados\.gob\.mx\/LeyesBiblio\/pdf\/LFPC\.pdf/);
    await page.reload({ waitUntil: 'networkidle' });
    await finding.waitFor();
    await page.getByText('Fuentes y detalles', { exact: true }).click();
    const exported = page.waitForEvent('download');
    await page.getByRole('button', { name: 'Exportar respuesta' }).click();
    const download = await exported;
    assert.equal(download.suggestedFilename(), 'better-call-saul-chat.txt');
    const content = await readFile(await download.path(), 'utf8');
    assert.ok(content.includes('Posible incumplimiento · Riesgo medio') && content.includes('Qué hacer: Conserva la etiqueta'));
    assert.ok(content.includes('https://www.diputados.gob.mx/LeyesBiblio/pdf/LFPC.pdf#page=3'));
    await page.setViewportSize({ width: 320, height: 780 });
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), 'La revisión de riesgo se desborda en móvil');
    await page.setViewportSize({ width: 1440, height: 1080 });
  });
  await check('Archivo de práctica desde Documentos, reintento y consulta de seguimiento', async () => {
    await go('Documentos');
    await page.getByRole('button', { name: 'Archivos de ejemplo para el chat' }).click();
    const library = page.getByRole('region', { name: 'Ejemplos para el chat' });
    assert.equal(await library.getByRole('button', { name: 'Archivos', exact: true }).getAttribute('aria-pressed'), 'true');
    await library.getByRole('link', { name: /^Descargar/ }).first().waitFor();
    assert.equal(await library.getByRole('link', { name: /^Descargar/ }).count(), 4);
    const sample = library.getByRole('button', { name: /Enviar a .*Orden de reparación/ });
    const responses = [];
    await page.route('**/api/consultations', async route => {
      const body = route.request().postDataJSON();
      responses.push(body);
      if (responses.length === 1) await route.fulfill({ status: 503, contentType: 'application/json', body: JSON.stringify({ detail: 'Interrupción simulada.' }) });
      else await route.continue();
    });
    try {
      simulatingChatOutage = true;
      await sample.evaluate(button => { button.click(); button.click(); });
      await page.getByRole('alert').filter({ hasText: 'Interrupción simulada' }).waitFor();
      simulatingChatOutage = false;
      assert.equal(await page.getByLabel('Mensaje', { exact: true }).inputValue(), responses[0].question);
      await page.getByRole('button', { name: 'Reintentar ejemplo' }).click();
      await page.locator('.chat-message.assistant').getByText('Fuentes y detalles', { exact: true }).click();
      await page.locator('.chat-message.assistant').getByRole('link', { name: 'orden-de-reparacion.docx' }).waitFor();
      assert.equal(responses.length, 2);
      assert.deepEqual(responses[0], responses[1]);
      assert.equal(responses[1].case_id, null);
      assert.deepEqual(responses[1].document_ids, []);
      await page.reload({ waitUntil: 'networkidle' });
      await page.locator('.chat-example-context').getByRole('link', { name: 'orden-de-reparacion.docx' }).waitFor();
      await page.getByLabel('Mensaje', { exact: true }).fill('¿De cuánto fue el anticipo?');
      const send = page.getByRole('button', { name: 'Enviar', exact: true });
      assert.equal(await send.isDisabled(), true);
      await page.getByRole('checkbox', { name: /Autorizo enviar/ }).check();
      const result = page.waitForResponse(r => r.url().endsWith('/api/consultations'));
      await send.click();
      assert.equal((await result).status(), 201);
      assert.equal(responses[2].example_id, 'orden-servicio');
      assert.equal(responses[2].conversation_id, responses[1].conversation_id);
    } finally { simulatingChatOutage = false; await page.unroute('**/api/consultations'); }
  });
  await check('Consultar los requisitos antes de abrir expediente y enviar la guía desde el chat', async () => {
    await go('Trámites');
    const acta = page.locator('.procedure-card').filter({ hasText: 'Preparar una copia de acta de nacimiento' });
    await acta.getByText('Ver qué necesitas').click();
    await acta.getByText('Acceso a una cuenta Llave MX.').waitFor();
    const guideRequest = page.waitForResponse(r => r.url().endsWith('/api/consultations') && r.request().method() === 'POST');
    await acta.getByRole('button', { name: /Explicar requisitos con/ }).click();
    const guideResponse = await guideRequest;
    assert.equal(guideResponse.status(), 201);
    const publicInput = guideResponse.request().postDataJSON();
    assert.equal(publicInput.example_id, 'guia-acta-nacimiento');
    assert.equal(publicInput.case_id, null);
    assert.deepEqual(publicInput.document_ids, []);
    await page.getByRole('heading', { level: 1, name: 'Chat', exact: true }).waitFor();
    await go('Chat');
    await page.getByRole('button', { name: 'Nuevo chat' }).click();
    const library = page.getByRole('region', { name: 'Ejemplos para el chat' });
    await library.getByRole('button', { name: 'Trámites', exact: true }).click();
    await library.locator('details').first().waitFor();
    assert.equal(await library.locator('details').count(), 3);
    const entry = library.locator('li').filter({ has: page.getByRole('button', { name: /Enviar a .*Preparar una copia/ }) });
    await entry.getByText('Ver qué necesitas').click();
    await entry.getByText('Acceso a una cuenta Llave MX.').waitFor();
    await entry.getByText('Apoyos opcionales').waitFor();
    await page.setViewportSize({ width: 320, height: 780 });
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
    await page.setViewportSize({ width: 1440, height: 1080 });
    const result = page.waitForResponse(r => r.url().endsWith('/api/consultations'));
    await entry.getByRole('button', { name: /Enviar a/ }).click();
    const reply = await (await result).json();
    assert.equal(reply.example_id, 'guia-acta-nacimiento');
    assert.ok(reply.citations.some(c => c.document_id === 'official:guide:acta-nacimiento'));
  });
  await check('Tres trámites de práctica y revisión completa de requisitos', async () => {
    await go('Trámites');
    const cards = page.locator('.procedure-card');
    await cards.first().waitFor();
    assert.equal(await cards.count(), 3);
    const panel = page.getByRole('region', { name: 'Revisión del trámite', exact: true });
    async function review(expectedStatus) {
      const submit = panel.getByRole('button', { name: 'Revisar con IA', exact: true });
      await submit.waitFor();
      assert.equal(await submit.isDisabled(), true);
      await panel.getByRole('checkbox', { name: /Autorizo/ }).check();
      const completion = page.waitForResponse(r => r.url().endsWith('/readiness') && r.request().method() === 'POST');
      await submit.click();
      const response = await completion;
      assert.equal(response.status(), 200, await response.text());
      const report = await response.json();
      assert.equal(report.practice, true);
      assert.equal(report.status, expectedStatus);
      const heading = page.getByRole('heading', { name: /Resultado de práctica/ });
      await heading.waitFor();
      return report;
    }
    for (const [procedure, expected] of [['corrección de CURP', 'ready'], ['copia de acta', 'incomplete'], ['PROFECO', 'incomplete']]) {
      const load = page.waitForResponse(r => /\/api\/procedures\/[^/]+\/example$/.test(r.url()));
      await cards.filter({ hasText: procedure }).getByRole('button', { name: /Probar con un ejemplo/ }).click();
      assert.ok((await load).ok());
      await page.getByText('Expediente de práctica', { exact: true }).waitFor();
      const report = await review(expected);
      if (procedure === 'corrección de CURP') {
        await page.getByText('Probar otra identificación', { exact: true }).click();
        const select = page.getByLabel('Identificación de ejemplo', { exact: true });
        for (const [scenario, status] of [['mismatch', 'needs_attention'], ['expired', 'needs_attention'], ['matching', 'ready']]) {
          await select.selectOption(scenario);
          const changed = page.waitForResponse(r => r.url().endsWith('/identification') && r.request().method() === 'PUT');
          await page.getByRole('button', { name: 'Usar esta identificación' }).click();
          assert.equal((await changed).status(), 200);
          const result = await review(status);
          assert.equal(result.items.find(i => i.id === 'identificacion').status, status === 'ready' ? 'ok' : 'issue');
        }
        const remove = page.getByRole('button', { name: 'Apartar de la revisión identificacion-vigente.txt' });
        await remove.click();
        await review('incomplete');
        const aside = page.getByRole('button', { name: 'Volver a incluir identificacion-vigente.txt' });
        if (!(await aside.isVisible())) await page.getByText('Archivos apartados', { exact: false }).first().click();
        await aside.click();
        await review('ready');
      }
      if (procedure === 'copia de acta') {
        const declaration = page.getByRole('group', { name: 'Antes de solicitar la copia' }).getByRole('checkbox');
        assert.equal(await declaration.count(), 3);
        for (const check of await declaration.all()) await check.check();
        assert.equal(await panel.getByRole('checkbox', { name: /Autorizo/ }).count(), 0);
        const updated = page.waitForResponse(r => r.url().endsWith('/readiness') && r.request().method() === 'POST');
        await panel.getByRole('button', { name: 'Actualizar confirmaciones' }).click();
        const local = await updated;
        assert.equal(local.request().postDataJSON().consent, false);
        assert.equal((await local.json()).status, 'ready');
      }
      if (procedure === 'PROFECO') {
        assert.equal(report.items.find(i => i.id === 'solicitud').status, 'missing');
        const upload = page.waitForResponse(r => r.url().includes('/api/pipeline/ingest') && r.request().method() === 'POST');
        await page.getByLabel(/Subir archivo para Formato de solicitud/).setInputFiles({
          name: 'relato-de-practica.txt', mimeType: 'text/plain',
          buffer: Buffer.from('Documento de práctica. Solicitud de queja de Ana López García a Casa Fresno, Durango. El ticket CF-014 registra $650 por la cafetera anunciada en $500. Solicito el reintegro de los $150 de diferencia.'),
        });
        assert.equal((await upload).status(), 201);
        await page.getByRole('button', { name: 'relato-de-practica.txt', exact: true }).waitFor();
        const narrative = await review('needs_attention');
        assert.equal(narrative.items.find(i => i.id === 'solicitud').status, 'unverified');
        const exampleLink = await page.getByRole('link', { name: /Descargar solicitud de práctica completada/ }).getAttribute('href');
        const exampleFile = await page.request.get(new URL(exampleLink, page.url()).href);
        assert.ok(exampleFile.ok());
        const formUpload = page.waitForResponse(r => r.url().includes('/api/pipeline/ingest') && r.request().method() === 'POST');
        await page.getByLabel(/Subir archivo para Formato de solicitud/).setInputFiles({
          name: 'formato-de-practica.txt', mimeType: 'text/plain',
          buffer: await exampleFile.body(),
        });
        assert.equal((await formUpload).status(), 201);
        await page.getByRole('button', { name: 'formato-de-practica.txt', exact: true }).waitFor();
        await review('ready');
      }
    }
    await page.reload({ waitUntil: 'networkidle' });
    await page.getByRole('heading', { name: /Resultado de práctica/ }).waitFor();
    await page.getByRole('button', { name: 'Redactar relato en Borradores' }).click();
    const form = page.getByRole('dialog', { name: 'Preparar un borrador' });
    assert.equal(await form.getByLabel(/^Tipo de escrito/).inputValue(), 'Descripción de hechos para queja');
    assert.match(await form.getByLabel(/^Expediente/).locator('option:checked').innerText(), /Casa Fresno/);
    await form.getByRole('button', { name: 'Cancelar' }).click();
  });
  assert.deepEqual(errors, [], 'Browser errors');
  await writeFile(path.join(out, 'mvp-browser-results.json'), JSON.stringify({ ai: 'mocked test fixture; no external API calls', checks, errors }, null, 2));
  console.log(`PASS ${checks.length} browser checks; screenshots saved in tmp/.`);
} catch (error) {
  if (page) await page.screenshot({ path: path.join(out, 'mvp-failure.png'), fullPage: true }).catch(() => {});
  console.error(error);
  process.exitCode = 1;
} finally {
  if (browser) await browser.close();
  for (const child of children.reverse()) {
    if (child.exitCode === null) {
      child.kill();
      await Promise.race([new Promise(resolve => child.once('exit', resolve)), delay(3000)]);
    }
  }
  for (const log of logs) await log.close();
  // Exact files created by this harness only; no recursive deletion or production DB access.
  for (const suffix of ['', '-journal', '-wal', '-shm']) {
    for (let attempt = 0; attempt < 12; attempt++) {
      try { await rm(database + suffix, { force: true }); break; }
      catch (error) {
        if (!['EBUSY', 'EPERM'].includes(error.code) || attempt === 11) throw error;
        await delay(250);
      }
    }
  }
}
