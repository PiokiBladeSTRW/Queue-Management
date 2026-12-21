import pytest
from server.app.token_manager import TokenManager
from server.app.token_model import Token
from concurrent.futures import ThreadPoolExecutor

def test_join():
    manager = TokenManager("temp_tokens.db")
    manager.clear_history()

    token1 = Token("Guest")
    manager.join(token1)

    token2 = Token("User")
    manager.join(token2)

    assert token1.user_name == "Guest"
    assert token2.user_name == "User"
    assert token1.id == 1
    assert token2.id == 2
    assert token1.display_id == 'T-1'
    assert token2.display_id == 'T-2'
    assert token1.pos == 0
    assert token2.pos == 1
    assert token1.status == "In Service"
    assert token2.status == "Waiting"

    assert manager.queue == [token1, token2]
    assert manager.get_length() == 2

def test_leave():
    manager = TokenManager("temp_tokens.db")
    manager.clear_history()

    for i in range(5):
        token = Token("Guest")
        manager.join(token)

    manager.leave()
    assert manager.get_length() == 4

    manager.leave()
    assert manager.get_length() == 3

def test_leave_more_than_tokens():
    manager = TokenManager("temp_tokens.db")
    manager.clear_history()

    for i in range(2):
        token = Token("Guest")
        manager.join(token)

    manager.leave()
    manager.leave()

    with pytest.raises(IndexError, match="Invalid Request! Queue is Empty!"):
        manager.leave()

def test_cancel():
    manager = TokenManager("temp_tokens.db")
    manager.clear_history()

    token1 = Token("Guest")
    token2 = Token("Guest")
    token3 = Token("Guest")

    manager.join(token1)
    manager.join(token2)
    manager.join(token3)

    manager.cancel(token2.id)

    assert manager.queue == [token1, token3]
    assert token3.pos == 1


def test_cancel_service_token():
    manager =TokenManager("temp_tokens.db")
    manager.clear_history()

    token1 = Token("Guest")
    token2 = Token("Guest")
    token3 = Token("Guest")

    manager.join(token1)
    manager.join(token2)
    manager.join(token3)

    manager.cancel(1)

    assert manager.queue == [token2, token3]
    assert token2.status == "In Service"


def test_cancel_non_existent_token():
    manager = TokenManager("temp_tokens.db")
    manager.clear_history()

    for i in range(2):
        token = Token("Guest")
        manager.join(token)

    with pytest.raises(ValueError, match ="Invalid Request! No user of such ID"):
        manager.cancel(3)


def test_cancel_completed_token():
    manager = TokenManager("temp_tokens.db")
    manager.clear_history()

    for i in range(3):
        token = Token("Guest")
        manager.join(token)

    manager.leave()

    with pytest.raises(ValueError, match ="Invalid Request! No user of such ID"):
        manager.cancel(1)


def test_info_non_existent_token():
    manager = TokenManager("temp_tokens.db")
    manager.clear_history()

    with pytest.raises(ValueError, match ="Invalid Request! No user of such ID"):
        manager.get_info('T-0')




def test_multi_token_join_together():
    manager = TokenManager("temp_tokens.db")
    manager.clear_history()

    def join(_):
        token = Token("Guest")
        manager.join(token)

        return token

    with ThreadPoolExecutor(max_workers = 50) as pool:
        tokens = list(pool.map(join, range(100)))

    ids = [t.id for t in tokens]

    assert len(set(ids)) == 100
    assert manager.get_length() == 100
