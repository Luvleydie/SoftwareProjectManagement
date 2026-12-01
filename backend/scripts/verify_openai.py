"""Small real-provider smoke test without personal files or credential output."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict

load_dotenv(Path(__file__).resolve().parents[1] / '.env', override=False)
from app.ai import AIError, generate_json


class ConnectionResult(BaseModel):
    model_config = ConfigDict(extra='forbid')
    message: str


def main():
    try:
        output, metadata = generate_json(
            'Responde en español con el JSON solicitado y message="Conexión de IA correcta".',
            {'task': 'Prueba técnica sin datos personales.'}, ConnectionResult,
        )
    except AIError as error:
        print(f'No se completó la generación: {error}')
        return 1
    print(f'Generación verificada con {metadata["provider"]} / {metadata["model"]}: {output.message}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
