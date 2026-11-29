check-data:
	python scripts/check_data.py

etl: check-data
	python -m greenlend.etl_zindi

train:
	python -m greenlend.train_a --model africa

priority:
	python -m greenlend.priority

green:
	python -m greenlend.etl_es

countries: green
	python -m greenlend.countries

train-quick:
	python -m greenlend.train_a --model africa --quick --out-dir /tmp/greenlend-quick

pipeline: etl train priority

verify:
	python scripts/verify_pipeline.py

inspect:
	python scripts/inspect_model.py

api:
	uvicorn greenlend.api:app --reload

ui:
	streamlit run app/Home.py

test:
	pytest -q

.PHONY: check-data etl train priority green countries train-quick inspect pipeline verify api ui test
