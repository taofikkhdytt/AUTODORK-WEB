def calculate_score(matches, weight):
    # Batasi matches maksimal 3 per keyword
    # Supaya keyword yang muncul 100x tidak jauh berbeda dengan yang muncul 5x
    capped_matches = min(matches, 3)
    return capped_matches * weight
