from eyrie_api.main import app

OPEN = {
    '/', '/api', '/health', '/api/auth/login',
    '/api/system/health', '/api/system/info', '/api/system/test',
}


def test_only_the_login_and_status_endpoints_are_open():
    without_login = {
        path for path, operations in app.openapi()['paths'].items()
        if any('security' not in operation for operation in operations.values())
    }
    assert without_login == OPEN
