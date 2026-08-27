# ORCA - GitHub + Streamlit Community Cloud

## Local run
```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

## GitHub
```bash
git init
git add .
git commit -m "Initial ORCA prototype"
git branch -M main
git remote add origin https://github.com/YOUR-USERNAME/orca-sih26176.git
git push -u origin main
```

## Streamlit Community Cloud
1. Sign in at https://share.streamlit.io with GitHub.
2. Click Create app.
3. Select the repository, branch `main`, and entrypoint `app.py`.
4. In Advanced settings > Python version, choose 3.12.
5. In Secrets, paste:
```toml
GEMINI_API_KEY = "YOUR_GEMINI_API_KEY"
```
6. Deploy.

Do not commit `.streamlit/secrets.toml` or `.env`.
