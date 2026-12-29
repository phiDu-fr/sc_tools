class HTTPException(Exception):
    """Remplace fastapi.HTTPException (mêmes arguments)."""

    def __init__(self, status_code, detail=None):
        super().__init__(detail)
        self.status_code = int(status_code)
        self.detail = detail
