import logging
from time import sleep

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.session import engine
from app.services.ai_providers import embedding_spec
from app.services.indexing import claim_index, index_document

logger = logging.getLogger(__name__)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    spec = embedding_spec()
    if spec is None:
        logger.info("PDF indexing is waiting for embedding provider configuration. Restart after updating .env.")
    else:
        logger.info("PDF indexing is ready.")
    try:
        while True:
            if spec is not None:
                try:
                    with Session(engine) as db:
                        claim = claim_index(db, spec)
                        if claim is not None:
                            index_document(db, spec, claim)
                            continue
                except SQLAlchemyError as error:
                    logger.warning("Index worker database request failed (%s).", type(error).__name__)
            sleep(2)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
