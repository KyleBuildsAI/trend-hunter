from setuptools import setup, find_packages

setup(
    name="trend-hunter",
    version="0.1.0",
    description="AI-powered trend detection for developer communities",
    author="Kyle",
    url="https://github.com/KyleBuildsAI/trend-hunter",
    packages=find_packages(),
    python_requires=">=3.10",
    install_requires=[
        "httpx>=0.27.0",
        "beautifulsoup4>=4.12.0",
        "typer>=0.12.0",
        "pyyaml>=6.0",
        "apscheduler>=3.10.0",
        "fastapi>=0.111.0",
        "uvicorn>=0.30.0",
        "jinja2>=3.1.0",
    ],
    entry_points={
        "console_scripts": [
            "trend-hunter=trend_hunter.cli:app",
        ],
    },
    classifiers=[
        "Development Status :: 3 - Alpha",
        "Programming Language :: Python :: 3",
        "License :: OSI Approved :: MIT License",
    ],
)
