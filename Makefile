sim:
	python pipeline.py --config config.yaml --mode sim

train:
	python pipeline.py --config config.yaml --mode train

eval:
	python pipeline.py --config config.yaml --mode eval

demo:
	python pipeline.py --config config.yaml --mode demo

all:
	python pipeline.py --config config.yaml --mode all

test:
	pytest tests/ -v

api:
	cd api && pip install -r ../requirements-api.txt && uvicorn api.main:create_app --factory --host 0.0.0.0 --port 8000

api-test:
	pytest tests/api/ -v

api-lint:
	flake8 api/ --max-line-length=100 --ignore=E203,W503,E221,E501,E741,E127,W391,E241,E226,F401,F841,F402,F811,E231,F541,W292

api-docker:
	docker build -t shwfs-ao-pipeline-api:latest .

api-smoke:
	BASE_URL=http://localhost:8000 python scripts/smoke_api.py

demo-assets:
	python pipeline.py --config config.yaml --mode sim
	python pipeline.py --config config.yaml --mode train
	python pipeline.py --config config.yaml --mode eval
	python -c "
from api.main import create_app
app = create_app()
svc = app.state.pipeline_service
from api.services.criteria_service import CriteriaService
from api.settings import get_settings
cs = CriteriaService(svc, get_settings())
print('criteria:', [c['criterion'] for c in cs.evaluate_all()])
"

openapi:
	python -c "
import json
from fastapi.testclient import TestClient
from api.main import create_app
app = create_app()
with TestClient(app) as client:
    spec = client.get('/openapi.json').json()
with open('docs/openapi.json', 'w') as f:
    json.dump(spec, f, indent=2)
print('Wrote docs/openapi.json')
"

clean:
	rm -rf data/processed/ models/ results/
