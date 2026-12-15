import logging
from time import sleep

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.session import engine
from app.services.account_cleanup import remove_next
from app.services.ingestion import claim_next, process_claim

logger = logging.getLogger(__name__)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logger.info("PDF worker is ready.")
    try:
        while True:
            try:
                with Session(engine) as db:
                    if remove_next(db):
                        continue
                    claim = claim_next(db)
                    if claim is not None:
                        process_claim(db, claim)
                        continue
                sleep(1)
            except SQLAlchemyError as error:
                logger.warning("Database unavailable to PDF worker (%s).", type(error).__name__)
                sleep(3)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
