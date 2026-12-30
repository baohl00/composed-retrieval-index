# Composed Retrieval Index

A website that lists papers on composed image and video retrieval, sorted by training type and then by method. It refreshes itself every day.

Each paper has its authors, venue, abstract, venue rank, links (free PDF, arXiv, publisher, code, Google Scholar) and BibTeX with a copy button.

## How it works

`.github/workflows/update.yml` runs daily at 02:17 UTC. It searches arXiv and Crossref, checks whether listed preprints have been published, sorts new papers with the rules in `scripts/classify.py`, commits the data and publishes the site. If one source is down, the other still runs, and `data/status.json` records it.

BibTeX follows Google Scholar's layout but comes from arXiv and publisher records. Google Scholar has no public interface and blocks automated copying, so each paper links to its Scholar page instead.

## Correct a label

New papers are sorted by keyword rules, so check them now and then. To fix one, add it to `data/overrides.json` under its arXiv ID or lower-case DOI:

```json
"2310.09291": {"training": "trainingfree", "method": "caption"}
```

Other fields: `task` (`image`, `video`, `both`), `domains`, `code`, `pdf`, `url`, `title`, `abstract`, `pub`, and `"hide": true` to remove a paper. The allowed training and method names are at the top of `scripts/classify.py`. Pushing the change republishes the site.

## Venue ranks

`data/venues.json` maps a venue's short name to its CCF (2026) and ICORE (2026) rank. A venue that is missing there shows no rank.

## Add a missing paper

Put its arXiv ID or DOI in `data/extra.json`. The next daily run fetches the rest. For a paper in neither source, add a full record under `manual`.

## Run it yourself

Python 3.9 or later; nothing to install.

```sh
python scripts/update.py            # newest papers
python scripts/update.py --full     # whole history
python scripts/update.py --offline  # rebuild from saved data
python -m http.server               # then open http://localhost:8000
```

## First-time setup

In the repository, open Settings, then Pages, and set Source to "GitHub Actions". Then run "Update and publish" from the Actions tab.

## Credits

Metadata from [arXiv](https://arxiv.org) and [Crossref](https://www.crossref.org). Some older papers were found through [Awesome-Composed-Image-Retrieval](https://github.com/haokunwen/Awesome-Composed-Image-Retrieval). Font: Archivo, under the SIL Open Font License.
