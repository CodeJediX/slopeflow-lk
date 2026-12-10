# Host the SlopeFlow LK drill on alwaysdata

The Free Public Cloud plan can run the FastAPI application and store a small SQLite pilot database on the same hosting account. Both apps use the account's HTTPS address. The hosted deployment runs labeled drills. [Free plan](https://www.alwaysdata.com/en/offers/) · [Python ASGI sites](https://help.alwaysdata.com/en/docs/web-hosting/languages/python/configuration/)

## Deploy

1. Create or sign in to the free alwaysdata account. Use its assigned address, `https://ACCOUNT.alwaysdata.net`. Register a deployment public SSH key and verify the server fingerprint shown under **Remote access → SSH/SFTP**. [SSH access](https://help.alwaysdata.com/en/docs/web-hosting/remote-access/ssh/)
2. From the project root, run `./scripts/upload-alwaysdata.ps1 -Account ACCOUNT -IdentityFile PATH_TO_SSH_PRIVATE_KEY`. The script uploads an allowlisted archive, installs Python dependencies in its release directory, and verifies backend startup before switching the current release.
3. Create a **User program** site for `ACCOUNT.alwaysdata.net`. Set the command to `sh /home/ACCOUNT/floodsentinel/current/deploy/alwaysdata/start.sh` and set the working directory to `/home/ACCOUNT/floodsentinel/current`. Keep the site's allocated `IP` and `PORT`. If a site already exists at that address, preserve it until its replacement is approved. [User program sites](https://help.alwaysdata.com/en/docs/web-hosting/sites/http-servers/user-program/)
4. Check `https://ACCOUNT.alwaysdata.net/api/health` for `"hosted": true` and `https://ACCOUNT.alwaysdata.net/api/coverage` for the pilot locations. Configure Google officer sign-in below, then open `/host/` and sign in. A fresh installation without Google configuration uses its private setup key.
5. Deliver the Android build with `./scripts/build-android.ps1 -BackendOrigin https://ACCOUNT.alwaysdata.net`. The APK uses this origin automatically, including when upgrading from the local build. Residents register with the hosted database on first use. In the drill build, **Enable background drill delivery** checks the hosted server while the Android app is minimized.

The database lives at `~/floodsentinel/state/pilot-demo.sqlite3`, outside versioned code releases and the web document root. A release switch preserves registrations, telemetry and alerts. The private officer key is in `~/floodsentinel/state/officer.key`. The upload archive contains the application source and public map assets. Keep the private pilot database and its key on the server.

## Google officer sign-in

Create a **Web application** OAuth client in Google Auth Platform and register the complete callback URI `https://ACCOUNT.alwaysdata.net/api/auth/google/callback`. SlopeFlow LK requests only the basic OpenID and verified email scopes. [OAuth clients](https://support.google.com/cloud/answer/15549257) · [Google OpenID Connect](https://developers.google.com/identity/openid-connect/openid-connect)

Save the deployment settings as `~/floodsentinel/state/google-oauth.json` with owner-only access. Set `client_id` and `client_secret` from the downloaded Google Web OAuth client, `origin` to the HTTPS site origin, and `officers` to an array of approved Gmail or Google Workspace addresses. The hosting launcher reads this file when the site restarts. For development, the `SLOPEFLOW_GOOGLE_OAUTH_FILE` environment variable can point to a private configuration file. Keep the configuration outside the repository and web document root.

When Google mode is active, the hosted console uses a secure session cookie for all officer routes. Verify that an approved account can open Reports and that the old officer key receives HTTP 401. The Windows launcher opens the hosted console in the default browser for Google sign-in. Android residents continue to use their town registration.

The hosted demo enables `SLOPEFLOW_GOOGLE_DEMO_VISITORS=1` so people with a verified Gmail or Google Workspace account can use the full test console, including the shared simulation and test broadcasts. The setting applies only in demo mode. Google Auth Platform must allow the account to sign in. [Google Auth audience settings](https://support.google.com/cloud/answer/15549945)

## Sri Lanka terrain

The signed-in web and desktop consoles default to 3D terrain. The elevation tiles ship with the release and can be refreshed with `python scripts/fetch-sri-lanka-terrain.py`. The refresh flattens below-sea-level terrain so the sea is rendered at its surface. The console uses a local coastline if the online basemap is unavailable and switches to the schematic when 3D rendering fails. The sources require no Google API key. [MapLibre GL JS](https://maplibre.org/maplibre-gl-js/docs/examples/3d-terrain/) · [OpenFreeMap and OpenStreetMap](https://openfreemap.org/) · [Mapzen elevation](https://registry.opendata.aws/terrain-tiles/) · [Natural Earth coastline](https://www.naturalearthdata.com/about/terms-of-use/)
