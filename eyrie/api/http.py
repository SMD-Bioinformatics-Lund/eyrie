"""Errors and request validation that match what the API returned when it ran on FastAPI."""

import json
import math
from typing import Any, Dict, List, Type, TypeVar

from flask import request
from pydantic import BaseModel, ValidationError

Model = TypeVar('Model', bound=BaseModel)


class HTTPException(Exception):
    """An error response with a JSON body of {"detail": detail}."""

    def __init__(self, status_code: int, detail: Any = None):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def _jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, Exception):
        return {}
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def _errors(error: ValidationError, location: str, missing_input: Any = ...) -> List[Dict[str, Any]]:
    errors = []
    for item in error.errors(include_url=False):
        item = {**item, 'loc': [location, *item['loc']]}
        if missing_input is not ... and item['type'] == 'missing':
            item['input'] = missing_input
        errors.append(_jsonable(item))
    return errors


def body(model: Type[Model]) -> Model:
    """The request's JSON body validated with model, or a 422 listing what is wrong."""
    data = request.get_data(cache=True)
    if not data:
        raise HTTPException(422, [{'type': 'missing', 'loc': ['body'], 'msg': 'Field required', 'input': None}])
    try:
        parsed = json.loads(data)
    except (ValueError, RecursionError) as e:
        raise HTTPException(422, [{'type': 'json_invalid', 'loc': ['body', getattr(e, 'pos', 0)], 'msg': 'JSON decode error',
                                   'input': {}, 'ctx': {'error': getattr(e, 'msg', str(e))}}])
    try:
        return model.model_validate(parsed, from_attributes=True)
    except ValidationError as e:
        raise HTTPException(422, _errors(e, 'body'))


def validated(model: Type[Model], data: Any) -> Model:
    """data validated with model, or a 422 listing what is wrong, as body() gives for a request body."""
    try:
        return model.model_validate(data)
    except ValidationError as e:
        raise HTTPException(422, _errors(e, 'body'))


def query(model: Type[Model]) -> Model:
    """The query string validated with model, or a 422 listing what is wrong."""
    try:
        return model.model_validate(request.args.to_dict())
    except ValidationError as e:
        raise HTTPException(422, _errors(e, 'query', missing_input=None))
