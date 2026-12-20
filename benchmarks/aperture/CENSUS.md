# Two apertures on 37 previously unused scans

The first [disjoint study](../results/attribution/) could not address 3,360 otherwise eligible fields because its frozen cache held no images for them. We subsequently requested every one of the 37 additional scans from the [official source](../gazette-confirm/NOTICE.md) and retained every position. This is a **new** census of the uncovered portion of that frame. It cannot retroactively change the inclusion probabilities or results of the earlier study. Its publication family remains the German Imperial Gazette.

Each field is represented twice. Keep the two panels separate and compare them in pairs.

- **Formula** follows the published scale and count rule used in the prior studies. Digit count is recoverable from the dimensions even after removing the count field. Angle, alignment, print width and contrast can also vary with scan.
- **Line** changes only the horizontal bounds to the publisher's TextLine extrema including both endpoints. This removes the explicit width formula. The line finder or annotator can still supply information through the placement of the box. Selection in both arms conditions on the publisher's label being a short number.

Neither input catalog contains an explicit count, digit names, punctuation, page identities or reference boxes on the full page. Each supplies an opaque identifier, a path to native grayscale pixels with additional horizontal context and a half-open rectangle defining the original crop within them. Different identifiers and permutations keep the two panels separate. Each fixed exposure includes two horizontal margins up to half of the original height. The external reference follows two rounds of human correction of machine text. We have no fresh human adjudication.

## Commitments before opening either panel

These digests of the two independently prepared packages precede inference. The first preparation commitment precedes image acquisition. The TextLine amendment was made during acquisition, after noticing that the original crop dimensions supplied the count, before preparing the alternate views.

| Record | Formula | Line |
|---|---|---|
| Preparation | `f8a7e43491302ddfab569adec384fde4394b57672ecccbdaf76b99d7442bec83` | `707082a49149d1307dfbc8316880f94ab40fcda9159277983151bb1b00fce998` |
| Blind inputs | `20a42c3ad099f2e62ad43e19db131dc899a4f9e1ab0cdafe61e03d99f8e5737b` | `950480b2c9230f3ed7d3f10c0f65a7a77cc1bc402e5b60f847e37c44e97da522` |
| Blind inventory | `de05d8c4e3fc62349114805d0927458d18f91cfcfc54097394562b41b6a444c3` | `4527cce68b85f6e7acc49e23eaffafade176d83bc62e833c08585b4ed7a93132` |
| Package inventory | `70e9cbc48981f04672db35067ece927c8ec7d009f59dff0c145142b58ba727dc` | `552509da18286394d6b357fbe7ad45b68c7b5a228fc52c0692b413f8e1f94a24` |

Local visual inference runs on the original inputs. In the [reader workflow](../../.github/workflows/aperture.yml) the development choice uses only the already released 600 examples. Predictions on both new panels require separate blind packages. Freeze thresholds, code and decisions before comparing the results to the original keys. File hashes establish identity. They cannot by themselves establish who knew a reference.

The geometry test was developed with the earlier 600 fields. The [reader controls](../../docs/research/ctc-window.md) use the same recognizer repeatedly. Any agreement between those controls has a common cause. The full study must retain all failures and distinguish a change of output from recovery of the reference.
