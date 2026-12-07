# v30 research sources (record only)

These files are a record of how the v30 integrated search was built: query
data preparation, training of the v25/v27 query models, evaluation of the
v30 candidate, and export of the v22 and v30 serving bundles.

They cannot be re-run from this repository. They import `train_v26`,
`search_v21` and `nli_probe_v28`, which are not included, and they read
intermediate outputs from Arfiace's original workspace.

To run the search itself, use `staywise_release.load_search()` at the repo
root with the exported v30 bundle (see `modules/1_search/integrated_search/README.md`).
You do not need to retrain anything.
