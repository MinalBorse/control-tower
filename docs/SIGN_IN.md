# Guide: real sign-in

The tower's roles are simulated by default. Streamlit has built-in sign-in with OpenID Connect (Google, Microsoft Entra ID,
Okta, Auth0 and others). The app switches it on automatically when it is configured.

## 1. Register the app with your identity provider
Create an OIDC client; set the redirect URI to `http://localhost:8501/oauth2callback` (and your deployed address later).

## 2. Create `.streamlit/secrets.toml` (never commit it)
```toml
[auth]
redirect_uri = "http://localhost:8501/oauth2callback"
cookie_secret = "a-long-random-string"
client_id = "..."
client_secret = "..."
server_metadata_url = "https://<your-provider>/.well-known/openid-configuration"
```
Restart the app: a **Log in** button appears in the sidebar. Check the Streamlit documentation for your provider's exact settings.

## 3. Map people to roles
Use the signed-in email (`st.user.email`) or a group claim from your provider to choose the role (CFO, plant manager, ...).
**Never** let the browser choose a role once real sign-in is on.
