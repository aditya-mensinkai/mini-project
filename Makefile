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

ui:            ## start backend API + frontend dev server (Ctrl-C stops both)
	bash scripts/dev.sh

ui-api:        ## run only the FastAPI backend
	.venv/bin/python -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --reload

clean:
	rm -rf data/processed/ models/ results/
