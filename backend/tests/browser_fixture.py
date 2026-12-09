"""Isolated browser-test server. Uses deterministic AI; never reads a real key.

Only launched by frontend/scripts/verify-mvp.mjs with a new database in tmp/.
This module is a test harness, never an application entrypoint for user data.
"""
import argparse
import hashlib
import os
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--database', required=True)
    parser.add_argument('--port', type=int, default=8000)
    parser.add_argument('--origin', default='http://127.0.0.1:5173')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    database = Path(args.database).resolve()
    if database.parent != (root / 'tmp').resolve() or not database.name.startswith('mvp-browser-') or database.exists():
        raise SystemExit('Use a new tmp/mvp-browser-*.db database. Existing databases are never opened.')
    database.parent.mkdir(parents=True, exist_ok=True)
    # Set before importing database/app; dotenv cannot overwrite these values.
    os.environ['JURIDIA_DATABASE_URL'] = 'sqlite:///' + database.as_posix()
    os.environ['JURIDIA_AI_PROVIDER'] = 'openai'
    os.environ['OPENAI_API_KEY'] = ''
    os.environ['GEMINI_API_KEY'] = ''
    os.environ['JURIDIA_EMBED_PROVIDER'] = 'openai'
    os.environ['JURIDIA_EMBED_DIMENSIONS'] = '3'
    os.environ['JURIDIA_OPENAI_MODEL'] = 'prueba-mock-sin-red'
    os.environ['JURIDIA_ADMIN_EMAILS'] = ''
    os.environ['JURIDIA_ALLOWED_ORIGINS'] = args.origin
    sys.path.insert(0, str(root / 'backend'))

    import uvicorn
    from app import main as application
    from app import workflows, legal, vector_search, procedure_readiness
    from app.examples import EXAMPLES, example_fields, make_example_image

    generation = {'provider': 'test-fixture', 'model': 'prueba-mock-sin-red',
                  'generated_at': '2026-11-22T12:00:00+00:00'}

    def status():
        return {'available': True, 'configured': True, 'verified': True, 'provider': 'openai',
                'model': 'prueba-mock-sin-red', 'detail': 'PRUEBA AUTOMATIZADA: proveedor simulado, sin red.'}

    # Only this isolated test harness recognizes the exact generated fixture bytes.
    # Production extraction always goes through the configured cloud provider.
    example_images = {hashlib.sha256(make_example_image(item['scenario'])).hexdigest():
                      item['scenario'] for item in EXAMPLES}

    def scan(_image_bytes, _mime_type):
        scenario = example_images.get(hashlib.sha256(_image_bytes).hexdigest())
        printed = example_fields(scenario or 'matching')
        fields = {key: printed[key] for key in ('full_name', 'curp', 'birth_date', 'address', 'expiry_date')}
        return ({'readable': True, 'document_kind': 'identification', **fields,
                 'confidence': .96, 'warnings': ['La tarjeta indica que es ficticia.'] if scenario == 'matching' else [],
                 'summary': 'Lectura simulada exclusivamente para pruebas de interfaz.',
                 'text': 'DOCUMENTO SINTÉTICO DE PRUEBA. ' + '. '.join(fields.values())}, generation)

    def generate(_system, data, schema, **_kwargs):
        samples = data.get('example_passages', [])
        sample_ids = [p['passage_id'] for p in samples]
        if schema is procedure_readiness.ProcedureAssessment:
            findings = []
            for requirement in data['requirements']:
                sources = data['documents']
                if requirement['id'] == 'solicitud':
                    sources = sorted(sources, key=lambda d: 'FF-PROFECO-2025-002' not in d['evidence_text'])
                doc = next((d for d in sources if d['evidence_text'].strip()
                            and (d['requirement_id'] == requirement['id'] or
                                 (d['kind'] != 'other' and d['kind'] in requirement['accepted_kinds']))), None)
                evidence = [{'document_id': doc['id'], 'quote': doc['evidence_text'].splitlines()[-1].split(']')[0].lstrip('[')}] if doc else []
                mismatched_id = doc and requirement['id'] == 'identificacion' and any(
                    field in doc['evidence_text'] for field in ('Ana López Garza', 'diciembre de 2020'))
                findings.append({'requirement_id': requirement['id'], 'status': 'issue' if mismatched_id else 'ok' if doc else 'missing',
                                 'detail': 'Contenido leído en el documento de prueba.' if doc else 'Falta el documento del requisito.',
                                 'evidence': evidence})
            value = {'items': findings}
        elif schema is legal.RiskOutput:
            sources = {p['document_id']: p['passage_id'] for p in data['official_legal_sources']}
            price = sources.get('official:lfpc-precios-cargos')
            value = {
                'answer': 'Vamos a comparar el precio anunciado con el cobro en tu ticket.',
                'cited_passage_ids': [], 'limitations': [], 'out_of_scope': False,
                'findings': [{'title': 'El precio del ticket', 'category': 'possible_breach', 'level': 'medium',
                              'exposure': 'La diferencia podría representar un cobro mayor al precio ofrecido.',
                              'mitigation': 'Conserva la etiqueta y el ticket, y solicita la aclaración al proveedor.',
                              'cited_passage_ids': [price, *sample_ids]}],
            }
            if not price:
                value['answer'] = 'Necesitamos identificar el trámite y el cobro para revisar el ejemplo.'
                value['findings'] = [{'title': 'Identificar el cobro', 'category': 'unclear', 'level': 'unknown',
                                      'exposure': 'Faltan datos para clasificar el cargo.', 'mitigation': 'Comprueba el concepto y la entidad.',
                                      'cited_passage_ids': sample_ids}]
        elif schema is legal.ConsultationOutput:
            passages = data.get('official_legal_sources', [])
            guide_id = 'guide:' + (data['event_context'].get('procedure_id') or '')
            guide = next((p for p in passages if p['passage_id'] == guide_id), None)
            cited = [guide['passage_id']] if guide else [passages[0]['passage_id']] if passages else []
            value = {'answer': 'Respuesta de prueba automatizada. Puedes organizar tus documentos y revisar las fuentes oficiales del catálogo antes de continuar.',
                     'cited_passage_ids': [*sample_ids, *cited],
                     'limitations': ['Respuesta simulada para comprobar la interfaz; no es asesoría.'], 'out_of_scope': False}
        else:
            value = {'text': 'BORRADOR DE PRUEBA. Este contenido simulado comprueba la persistencia del editor sin usar un proveedor externo.',
                     'limitations': ['Contenido de prueba automatizada.']}
        return schema.model_validate(value), dict(generation)

    application.ai_status = status
    workflows.scan_image = scan
    legal.generate_json = generate
    procedure_readiness.generate_json = generate
    vector_search.embed_texts = lambda texts, **_kwargs: [[1.0, 0.0, 0.0] for _ in texts]
    vector_search._key = lambda _config: 'mock-fixture-no-network'
    uvicorn.run(application.app, host='127.0.0.1', port=args.port, log_level='warning')


if __name__ == '__main__':
    main()
