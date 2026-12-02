---
{
  "date": "2026-11-30",
  "id": "hole-finding-reviews-add-machinery",
  "kind": "lesson",
  "level": "principle"
}
---
## hole-finding-reviews-add-machinery (November 30, 2026)

**Rule**: Reviews that only ask "what is wrong or missing?" make a design grow every time. At fixed points, review for cuts as well: list each mechanism with its cost and whether the failure it guards against has ever happened. Review the proposed cuts as hard as the features.

**Why**: six build steps each ended in a review that found real holes, and every fix added rules; nobody asked what could go until the owner did. The complexity review then cut about a quarter of the design. But three of the author's own simplifications were unsafe (no seed list, one shared queue, a merged verification), and only outside reviewers caught them. The author's estimate of the saving was also about double the real one.