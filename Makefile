etl:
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

.PHONY: etl train pipeline api ui test
