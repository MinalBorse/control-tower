# Guide: deploy a public demo

Demo mode needs no API key, so a public demo costs nothing in AI calls.

## Option A: Streamlit Community Cloud (easiest)
1. Make the repository public (run `git grep -n "sk-or-"` first: it must print nothing).
2. On share.streamlit.io, choose the repository, the branch `main` and the file `app.py`.
3. Add secrets (only if you want live mode) in the app settings, not in the code.
The full tower has 19 copilots; check the platform's current resource limits. A single copilot always fits.

## Option B: Docker (any host: Render, Railway, a server)
```bash
docker build -t werknord-tower .
docker run -p 8501:8501 werknord-tower
```
Pass keys with `-e OPENROUTER_API_KEY=...`, never bake them into the image.

## Option C: Hugging Face Spaces
Create a Space with the Docker template and push this repository; the Dockerfile is ready. Check the Space's current setup guide.
