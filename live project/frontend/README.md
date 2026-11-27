# Frontend

This directory is a framework-free HTML/CSS/JavaScript client. `assets/js/config.js` is the single API-base configuration point. Fetch requests include credentials and receive a per-session CSRF token from the Flask backend. Serve it locally with `python -m http.server 5500`.
