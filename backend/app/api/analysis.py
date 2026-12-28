from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from app.api.presentations import DeckId
from app.models.provider import ProviderError
from app.schemas.analysis import DeckAnalysis
from app.schemas.presentation import Presentation
from app.services import presentations
from app.services.analysis_runs import AnalysisRunner

router = APIRouter(prefix="/presentations/{deck_id}/analysis", tags=["analysis"])


def get_runner(request: Request) -> AnalysisRunner:
    return request.app.state.analysis


def get_deck(deck_id: DeckId) -> Presentation:
    deck = presentations.get_presentation(deck_id)
    if deck is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Presentation not found.")
    return deck


Runner = Annotated[AnalysisRunner, Depends(get_runner)]
Deck = Annotated[Presentation, Depends(get_deck)]


# These are async so they run on the event loop, where the runner lives
@router.post("", status_code=status.HTTP_202_ACCEPTED)
async def start_analysis(deck: Deck, runner: Runner, response: Response) -> DeckAnalysis:
    """Analyze missing and failed slides. Returns 200 if there is nothing to do."""
    try:
        running = runner.start(deck)
    except ProviderError as error:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, str(error)
        ) from error
    if not running:
        response.status_code = status.HTTP_200_OK
    return runner.status(deck)


@router.get("")
async def read_analysis(deck: Deck, runner: Runner) -> DeckAnalysis:
    return runner.status(deck)
