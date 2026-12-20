"""The pages' calls to the API, which runs in this same app: requests to INTERNAL_API_URL are handled in-process
instead of going over the network, so a page never waits for a free server thread to answer its own API calls."""

from urllib.parse import urlsplit

import requests
from flask import current_app
from requests.adapters import BaseAdapter
from requests.structures import CaseInsensitiveDict

INTERNAL_API_URL = 'http://eyrie.internal'


class InProcessAdapter(BaseAdapter):
    def send(self, request, **kwargs):
        url = urlsplit(request.url)
        path = url.path + (f'?{url.query}' if url.query else '')
        answer = current_app.test_client().open(path, method=request.method, headers=dict(request.headers),
                                                data=request.body)
        response = requests.Response()
        response.status_code = answer.status_code
        response.headers = CaseInsensitiveDict(answer.headers)
        response._content = answer.get_data()
        response.encoding = 'utf-8'
        response.url = request.url
        response.request = request
        response.reason = answer.status.partition(' ')[2]
        return response

    def close(self):
        pass


api = requests.Session()
api.mount(INTERNAL_API_URL, InProcessAdapter())
