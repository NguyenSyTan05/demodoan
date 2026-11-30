from datetime import timedelta

from flask_jwt_extended import create_access_token


def test_expired_lecturer_token_is_rejected_before_class_query(app, client):
    with app.app_context():
        token = create_access_token(
            identity="gv@example.com",
            additional_claims={"role": "giang_vien"},
            expires_delta=timedelta(seconds=-10),
        )

    response = client.get(
        "/auth/lecturer/classes",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401
    assert response.get_json()["msg"] == "Token has expired"
