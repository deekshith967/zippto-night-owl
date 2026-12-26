"""Fixed sentences against new results: what is claimed, and what happens if it no longer holds."""


class WordsNoLongerFit(ValueError):
    """The files may be fine, but a sentence of the pages is not. Another run changes nothing."""


def require(claims: dict[str, bool], about: str, error: type[ValueError] = ValueError) -> None:
    """Stop, and name every claim that does not hold."""
    wrong = [claim for claim, holds in claims.items() if not holds]
    if wrong:
        raise error(f"{about}: {', '.join(wrong)}")
