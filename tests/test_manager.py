import pytest
from server.app.manager import TokenManager
from server.app.token_model import Token
from concurrent.futures import ThreadPoolExecutor

def test_join():
    manager = TokenManager("temp_tokens.db")
    manager.clear_history()
    manager.start_queue()    

    token1 = Token("Guest")
    manager.join(token1, 2)

    token2 = Token("User")
    manager.join(token2, 2)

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

    assert manager.queues[2].queue == [token1, token2]
    assert manager.get_length(2) == 2

def test_leave():
    manager = TokenManager("temp_tokens.db")
    manager.clear_history()
    manager.start_queue()    

    for i in range(5):
        token = Token("Guest")
        manager.join(token, 2)

    manager.leave(2)
    assert manager.get_length(2) == 4

    manager.leave(2)
    assert manager.get_length(2) == 3

def test_leave_more_than_tokens():
    manager = TokenManager("temp_tokens.db")
    manager.clear_history()
    manager.start_queue()    

    for i in range(2):
        token = Token("Guest")
        manager.join(token, 2)

    manager.leave(2)
    manager.leave(2)

    with pytest.raises(IndexError, match="Invalid Request! Queue is Empty!"):
        manager.leave(2)

def test_cancel():
    manager = TokenManager("temp_tokens.db")
    manager.clear_history()
    manager.start_queue()    

    token1 = Token("Guest")
    token2 = Token("Guest")
    token3 = Token("Guest")

    manager.join(token1, 2)
    manager.join(token2, 2)
    manager.join(token3, 2)

    manager.cancel(token2.id, 2)

    assert manager.queues[2].queue == [token1, token3]
    assert token3.pos == 1

def test_cancel_service_token():
    manager =TokenManager("temp_tokens.db")
    manager.clear_history()
    manager.start_queue()    

    token1 = Token("Guest")
    token2 = Token("Guest")
    token3 = Token("Guest")

    manager.join(token1, 2)
    manager.join(token2, 2)
    manager.join(token3, 2)

    manager.cancel(1, 2)

    assert manager.queues[2].queue == [token2, token3]
    assert token2.status == "In Service"

def test_cancel_non_existent_token():
    manager = TokenManager("temp_tokens.db")
    manager.clear_history()
    manager.start_queue()    

    for i in range(2):
        token = Token("Guest")
        manager.join(token, 2)

    with pytest.raises(ValueError, match ="Invalid Request! No user of such ID"):
        manager.cancel(3, 2)

def test_cancel_completed_token():
    manager = TokenManager("temp_tokens.db")
    manager.clear_history()
    manager.start_queue()    

    for i in range(3):
        token = Token("Guest")
        manager.join(token, 2)

    manager.leave(2)

    with pytest.raises(ValueError, match ="Invalid Request! No user of such ID"):
        manager.cancel(1, 2)

def test_info_non_existent_token():
    manager = TokenManager("temp_tokens.db")
    manager.clear_history()
    manager.start_queue()    

    with pytest.raises(ValueError, match ="Invalid Request! No user of such ID"):
        manager.get_info('T-0', 2)



def test_multi_token_join_together():
    manager = TokenManager("temp_tokens.db")
    manager.clear_history()
    manager.start_queue()    

    def join(_):
        token = Token("Guest")
        manager.join(token, 2)

        return token

    with ThreadPoolExecutor(max_workers = 50) as pool:
        tokens = list(pool.map(join, range(100)))

    ids = [t.id for t in tokens]

    assert len(set(ids)) == 100
    assert manager.queues[2].get_length() == 100
    
