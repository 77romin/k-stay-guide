Vendored browser builds (Apache-2.0):
- pdfjs/: pdfjs-dist 6.5.438 (https://github.com/mozilla/pdf.js)
- hwpjs/: hwp.js 0.0.3 (https://github.com/hahnlee/hwp.js), bundled with cfb 1.2.2 and pako 1.0.11 via esbuild
- hwpjs/distdoc.js: our converter for HWP distribution documents (ViewText → BodyText), uses aes-js 3.1.2 (MIT), bundled into hwp.bundle.js
- hwpjs/hwp-esm.patched.js: hwp.js 0.0.3 ESM source with one fix in splitTable (rows taller than a page recursed forever); hwp.bundle.js is built from it
