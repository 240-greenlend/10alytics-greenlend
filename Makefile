check-data:
	python scripts/check_data.py

etl: check-data
	python -m greenlend.etl_zindi

train:
	python -m greenlend.train_a --model africa

pipeline: etl train

api:
	uvicorn greenlend.api:app --reload

ui:
	streamlit run app/Home.py

test:
	pytest -q

.PHONY: check-data etl train pipeline api ui test
