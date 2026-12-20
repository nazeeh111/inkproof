# Validation record

The sample was prepared locally on 20 December 2026. No verifier or recognizer scored any position.

- The deposited ZIP matched its publisher-reported size and MD5. Its SHA-256 is `cba67835dada2ec95052894932bbdab43ea03add034ae255d172249636f4b58a`. The release folder's abbreviated suffix differs from the commit in the archive comment. Every Git blob matched the pinned release tree. The first and last sampled XML files also matched direct, commit-pinned GitHub downloads. A new retrieval of the first selected scan produced the same JPEG bytes.
- The 13 distinct image sources total 121,431,586 bytes. For each of the 600 positions, a direct check started at the original XML table and native scan. It verified the label, geometry, source image dimensions and crop pixels against the published files.
- An initial validation assertion compared the complete ledger's review order against the catalogs' opaque-ID order. Sorting by ID in the auditor fixed that comparison. The sampling, screen and data files were unchanged. Both the main and replica catalogs then passed.
- A fresh rebuild from the verified cache reproduced the selection ledger, all native crop PNGs and review sheets, the blind inputs, the sealed catalogs, and the context counts byte for byte.
- Five negative controls changed only in-memory copies of real records. The auditor rejected a leaked answer, a missing field, a changed digit count, a moved box and a revised observation. It then accepted the unchanged sample.

The commitments and checks establish the local files' identities and internal consistency. They provide no external timestamp or guarantee of generalization. The [usage notes](README.md) explain the layout and limitations.
