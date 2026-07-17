from app.models import Claim
from app.services.clustering.raw_item_clusterer import token_similarity


def claim_similarity(left: Claim | None, right: Claim | None) -> float:
    if left is None or right is None:
        return 0
    return token_similarity(left.text, right.text)


def cluster_claim_similarity(claims: list[Claim]) -> float:
    if len(claims) < 2:
        return 0
    scores = [
        claim_similarity(left, right)
        for index, left in enumerate(claims)
        for right in claims[index + 1 :]
    ]
    return max(scores) if scores else 0
