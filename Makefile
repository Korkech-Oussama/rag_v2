


clean:
	rm -rf src/pycache data/output .mypy_cache llm_sdk/llm_sdk/pycache +
	find . -type d -name "__pycache__" -exec rm -rf {} +
	find . -type d -name ".mypy_cache" -exec rm -rf {} +