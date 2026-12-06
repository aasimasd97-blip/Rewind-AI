from pydantic import BaseModel


class HealthPayload(BaseModel):
    service: str
    ok: bool = True


if __name__ == "__main__":
    print(HealthPayload(service="rewind-demo").model_dump())
