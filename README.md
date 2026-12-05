# Map & Script Portfolio

A simple, fast portfolio site for maps and Python/R scripts. Plain HTML, CSS and JavaScript —
no build step, no frameworks — so it runs on GitHub Pages as-is.

## Publish on GitHub Pages

1. Create a new **public** repository on GitHub.
   - Name it `YOUR-USERNAME.github.io` to get the site at `https://YOUR-USERNAME.github.io`, **or**
   - give it any name (e.g. `portfolio`) to get `https://YOUR-USERNAME.github.io/portfolio`.
2. Upload everything in this folder to the repository (on GitHub: **Add file → Upload files**, drag the
   contents in, then **Commit changes**). Keep the folder structure as it is.
3. Go to **Settings → Pages**. Under **Build and deployment**, set **Source** to *Deploy from a branch*,
   choose the `main` branch and the `/ (root)` folder, then **Save**.
4. Wait a minute or two; the address appears at the top of the Pages settings.

Any change you commit later goes live automatically within a minute or two.

## Edit your content

Everything you'd normally change lives in **`content.js`**:

- **Name, role, tagline, about text, skills** — edit the text at the top.
- **Links** — set your GitHub, LinkedIn and email; leave any as `""` to hide it.
- **Add a map** — put the image in `maps/`, then add an entry to `maps`:
  ```js
  { title: "My map", image: "maps/my-map.jpg", description: "One or two sentences.", tags: ["LiDAR"], year: "2026" },
  ```
- **Add a script** — put the file in `scripts/`, then add an entry to `scripts`:
  ```js
  { title: "What it does", file: "scripts/my_script.py", language: "python", description: "…", tags: ["GeoPandas"] },
  ```
  `language` is `"python"` or `"r"`; it sets the badge, the filter and the syntax highlighting.

The three maps in `maps/` are **samples** — replace them with your own and delete the sample files.
Map images look best around 1600–2400 px wide, saved as JPG (or PNG for maps with lots of flat colour).

> Before publishing, remove anything that belongs to a client or employer, or that you don't have
> permission to share publicly (client names, data, logos, internal paths).

## Preview on your computer

Scripts are loaded from the `scripts/` folder, which browsers block when you double-click
`index.html`. Run a tiny local server from this folder instead:

```bash
python -m http.server
```

then open <http://localhost:8000>.

## Files

```
index.html            page structure (rarely needs editing)
content.js            ← all your content
assets/css/style.css  colours, fonts, layout
assets/js/main.js     builds the page from content.js
assets/img/           favicon and the contour background
maps/                 your map images
scripts/              your .py and .R files
.nojekyll             tells GitHub Pages to serve files as-is
```

To change the accent colour, edit `--accent` at the top of `assets/css/style.css`.
