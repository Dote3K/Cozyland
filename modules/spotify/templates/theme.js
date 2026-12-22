// Spotify only reads its stylesheets at launch; watching them lets a theme change land without stopping the music.
(function cozyland() {
	const files = ["colors.css", "user.css"];
	const seen = {};

	async function check() {
		for (const file of files) {
			try {
				const text = await (await fetch(`/${file}?t=${Date.now()}`, { cache: "no-store" })).text();
				if (seen[file] !== undefined && seen[file] !== text) {
					const link = document.querySelector(`link.userCSS[href^="${file}"]`);
					if (link) link.href = `${file}?t=${Date.now()}`;
				}
				seen[file] = text;
			} catch {
				return;
			}
		}
	}

	check();
	setInterval(check, 2000);
})();
