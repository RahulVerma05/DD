# Put Desi Daulat online

This package is a prototype. It does not come with an already-hosted website. You will need GitHub and Render accounts.

## 1. Upload the project to GitHub

1. Extract the ZIP on your computer.
2. Sign in to GitHub and create an empty repository (for example, `desi-daulat`).
3. Open the new repository and choose **Add file → Upload files**.
4. Upload the *contents* of the extracted folder, including the `frontend` folder, `server.py`, `requirements.txt`, and `render.yaml`. They need to be at the repository's top level; `frontend/index.html` must stay inside the `frontend` folder.
5. Commit the files.

## 2. Deploy on Render

1. Sign in at https://render.com/ and connect your GitHub account if prompted.
2. Choose **New → Blueprint**, select your new repository, and follow the prompts to deploy the included `render.yaml`. It specifies a free Python web service; review the displayed plan and any charges before confirming.
3. Wait for the build and deployment to finish. Open the web service's `onrender.com` URL from the Render dashboard.
4. Share that URL with your friends. Everyone can open it on their phone or computer, create a private room, and join with the room code.

Alternatively create a **Web Service** (not a Static Site) manually using runtime Python, build command `pip install -r requirements.txt`, start command `python server.py`, and the free plan if available.

## Important limitations

- The included free hosting configuration is intended for testing. Free Render web services may sleep after inactivity and take time to wake. Review Render's current terms and limits: https://render.com/docs/free
- Rooms and games are kept in the server's memory. They are lost if the server restarts or deploys. Keep just one server instance; multiple independent instances will not share rooms.
- The prototype does not yet have persistent accounts, player-to-player trades, moderation, a full card deck, a security audit, or production load testing. Do not collect payment or market it as a production-ready game without further work.
