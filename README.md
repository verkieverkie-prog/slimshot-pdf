# SlimShot PDF: local Firefox release checks

The extension is intended for desktop Firefox 126 or newer. Free: a single visible viewport, annotations/redaction and PNG or one-page PDF export. Planned Pro price: $24 once for ordered multi-capture packets, captions and size controls. This repository's ZIP is an **unsigned local test artifact**, not an AMO release or proof that paid activation is available.

## Build and verify (no account)

From this directory on Linux x86-64 with Python 3.11+ and curl:

```sh
sh tools/bootstrap-qa.sh
export PATH="/tmp/slimshot-qa/node-v22.24.0-linux-x64/bin:/tmp/slimshot-qa/node_modules/.bin:$PATH"
python3 tools/test_package.py
python3 tools/package.py --src extension --lint
(cd dist && sha256sum -c *.zip.sha256)
python3 tools/firefox_smoke.py dist/slimshot-pdf-*.zip
```

Use the specific ZIP path if `dist` contains more than one version; for other source layouts pass the directory **containing manifest.json** to `--src`. For a subsequent release, pass `--id 'the-previous-release-id'` to reject an ID change. `bootstrap-qa.sh` downloads pinned QA tools outside the repository; skip it if you already have a supported Node and Mozilla `web-ext` for lint. `SLIMSHOT_QA` overrides the temp tool directory (adjust `PATH` accordingly). Package creation without `--lint` uses only Python; it is not equivalent to a linted release candidate.

The packager reads only the extension directory. It rejects symlinks, extra binary types, hidden paths, host permissions, optional permissions, any permission set other than activeTab and storage, a mismatched Firefox ID, a different minimum version and any data declaration other than `required: ["none"]`. It checks local references and screens common remote code and private-key patterns. This is defense in depth, not a proof: review every bundled file and every runtime network/resource load. Never put a private key, signer, test fixture, customer license or toolchain inside the extension.

ZIP entries are sorted with fixed timestamps, Unix mode and stored bytes. The SHA-256 sidecar identifies exactly that artifact. `--lint` runs Mozilla `web-ext lint` against an extraction of the finished ZIP before writing it. Review all warnings. Expected for minimum 126: older Firefox does not recognize the newer data-collection declaration (desktop before 140, Android before 142). This declaration does not enforce local-only behavior by itself.

The Firefox smoke script installs the ZIP temporarily into a **fresh headless profile**, checks the installed ID/version and loads every packaged HTML page. It never uses the owner's browser profile. No ZIP argument tests only the Firefox environment. To exercise the packager, linter and browser together on a synthetic fixture, use `SLIMSHOT_QA_TEST_FIXTURE=1 python3 tools/test_package.py`. A fixture pass does not certify the product.

## Installed ZIP tests

Run `python3 tools/firefox_export_check.py dist/slimshot-pdf-0.1.0.zip`, `python3 tools/firefox_capture_check.py dist/slimshot-pdf-0.1.0.zip` and `python3 tools/firefox_pro_check.py dist/slimshot-pdf-0.1.0.zip`. The toolbar test requires Xvfb and xdotool and creates a separate display for a fresh Firefox profile; the export checks require Poppler and ImageMagick. The Pro test checks that the release ZIP rejects the QA token, then exercises paid controls in a disposable copy of that ZIP with only the public verification key replaced. The temporary QA token cannot activate a production installation. Also run `node tests/test_license.mjs`, `node tools/test_metrics.mjs` and `python3 tests/test_exports.py`. A simulated analytics test does not verify the hosted dashboard.

## Interactive acceptance

Use `web-ext run --source-dir extension --firefox /tmp/slimshot-qa/firefox/firefox --no-reload` with a fresh profile, or temporarily load the ZIP from `about:debugging` > This Firefox. Use two local HTML fixture pages with high-contrast labels and a synthetic secret, never personal tabs. Check these separately from install smoke:

1. Click the toolbar action on an ordinary page. Confirm the extension captures only the visible viewport. Check that capture is refused on a restricted browser page without damaging the packet.
2. Add a solid redaction over the synthetic secret. Export PNG and PDF. Open the actual files in independent viewers, including a PDF image extractor. Verify no original image, sensitive pixels, text layer or undo data survives in the exported files. Inspect edges at high zoom. Compare dimensions and annotation placement after scaling.
3. With no valid license, single-image and single-page export work; paid packet actions stay unavailable. Reject malformed or edited licenses. Exercise paid behavior only with a legitimately issued QA license matching the verifier. Do not create a signing utility or key in this repo. Do not treat an untested paid path as passed.
4. Test capture across tabs up to the 20-page limit, drag/reorder, captions, discard and exports. Compare the predicted byte count with the final PDF's exact file size. Verify legibility, page order, captions, lifecycle/cleanup and handling of oversized inputs. No screenshot, title, URL, license or analytics traffic should leave the extension.

## Release boundary

No signing, upload, AMO account creation, checkout or publication is performed by these tools. Before any submission, separately verify publisher access, reviewer instructions, the precise free/paid disclosure, privacy text, working product behavior on supported Firefox versions, paid fulfillment, and the authorized landing page's live payment and analytics checks. Do not claim a released version, an available checkout, a successful sale or AMO approval from local checks.
