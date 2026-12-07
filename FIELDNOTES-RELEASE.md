# Fieldnotes protected release candidate

The private Railway HTTPS deployment was tested in Chrome with the public Sentence-BERT paper. Verified: consent before inference, three cited findings, PDF page jump, Markdown export, and clearing. Hosted HTTP smoke also passed page-17 evidence, access isolation, PNG source preview, PDF export, and deletion. The candidate passed 32 Python tests.

- Exact tested source commit: `e8ee526eff2413e0e83b9e3a46d105b71414fa9d`.
- Existing review branch base: `8a915b4a40acd9c7af3aa5581a5bb21d4ef3afe2`.
- This branch carries the source **as a Git bundle and patch**, not as an update to the existing review branch or to `master`.
- The bundle SHA-256 is `85d8ca650615e530bcfefc0d853b4213cce318ea2ec2ae48a2801c71840d65a8`.

To apply the exact prepared commit in a clone, verify the bundle, fetch its HEAD, then fast-forward the existing review branch. Review the changes before merging anything.

```sh
git switch euler/showcase-redesign-master
git bundle verify /path/to/fieldnotes-release.bundle
git fetch /path/to/fieldnotes-release.bundle HEAD
git merge --ff-only FETCH_HEAD
git push origin euler/showcase-redesign-master
```

No credentials are included. The live deployment remains access-protected; it is not an anonymous public AI endpoint.
