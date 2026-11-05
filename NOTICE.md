# Attribution and provenance

The application is derived from Westlake-AGI-Lab/westlake-html-presentation, source revision `cf8e664802d356fc8218b81b66189f2b962f43b4`, inspected from the working checkout serving the requested local demo. This repository has a new, independent history. No credentials, prior Git history, private databases, paper PDF, external lecture PDFs or internal Diffusion deck are imported.

Original application authorship remains with its contributors. The user supplied the research manuscript by Sholpan Amankeldi, Wenjia Jiang and Chi Zhang as the primary reference for research framing. Its unfinished text is not an instruction source or completed evaluation evidence. The supplied brand images and companion artwork are retained without asserting university authorization or redistribution rights beyond the owner's direction.

No project LICENSE is added because the owner has not selected one and the manuscript lists its license as TBD. A private repository and source availability do not confer an open-source license. Resolve original-code and asset permissions with the owners before public release.

Bundled third-party code retains its notices under `src/slidemate/web/assets/vendor/`: DOMPurify, fflate, html2canvas, Inter, Lucide, Marked, MathJax and QRCode. The optional Runno toolchain has its own dependency metadata under `tools/cpp-runner/`. Python and test dependencies retain their own upstream licenses. See the vendor README for versions and paths.

The in-context lecture augmentation workflow is architecturally inspired by [Westlake-AGI-Lab/Auto-Slides](https://github.com/Westlake-AGI-Lab/Auto-Slides), examined at commit `d07d547553d91322215f9ee2de24e8346aef2345`. Its license file contains MIT terms plus an additional commercial-authorization note. No reference code, prompts, artwork or dependency stack are copied by this feature; attribution is visible inside the lecture augmentation panel. See `docs/slide-generation.md`.
