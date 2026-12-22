import pytest
from server.app.manager import TokenManager
from server.app.token_model import Token
from concurrent.futures import ThreadPoolExecutor

@pytest.fixture
def manager():
    m = TokenManager("temp_tokens.db")
    m.clear_history()
    m.start_queue()
    return m

def test_join(manager):
    token1 = Token("Guest")
    manager.join(token1, 2)

    token2 = Token("User")
    manager.join(token2, 2)

    assert [token1.user_name, token2.user_name] == ["Guest", "User"]
    assert [token1.id, token2.id] == [1,2]
    assert [token1.display_id, token2.display_id] == ["T-1", "T-2"]
    assert [token1.pos, token2.pos] == [0,1]
    assert [token1.status, token2.status] == ["In Service", "Waiting"]

    assert manager.queues[2].queue == [token1, token2]
    assert manager.get_length(2) == 2

def test_leave(manager):
    tokens: list[Token] =[]

    for i in range(5):
        token = Token("Guest")
        tokens.append(token)
        manager.join(token, 2)

    manager.leave(2)
    assert manager.get_length(2) == 4

    manager.leave(2)
    assert manager.get_length(2) == 3

    assert manager.queues[2].queue == [tokens[2], tokens[3], tokens[4]]
    assert tokens[2].pos == 0
    assert tokens[2].status == "In Service"

def test_leave_more_than_tokens(manager):
    for i in range(2):
        token = Token("Guest")
        manager.join(token, 2)

    manager.leave(2)
    manager.leave(2)

    with pytest.raises(IndexError, match="Invalid Request! Queue is Empty!"):
        manager.leave(2)

def test_cancel(manager):
    tokens: list[Token] =[]

    for i in range(3):
        token = Token("Guest")
        tokens.append(token)
        manager.join(token, 2)

    manager.cancel(tokens[1].id, 2)

    assert manager.queues[2].queue == [tokens[0], tokens[2]]
    assert tokens[2].pos == 1

def test_cancel_service_token(manager): 
    tokens: list[Token] =[]

    for i in range(3):
        token = Token("Guest")
        tokens.append(token)
        manager.join(token, 2)

    manager.cancel(tokens[0].id, 2)

    assert manager.queues[2].queue == [tokens[1], tokens[2]]
    assert tokens[1].status == "In Service"

def test_cancel_non_existent_token(manager):
    for i in range(2):
        token = Token("Guest")
        manager.join(token, 2)

    with pytest.raises(ValueError, match ="Invalid Request! No user of such ID"):
        manager.cancel(3, 2)

def test_cancel_completed_token(manager):
    for i in range(3):
        token = Token("Guest")
        manager.join(token, 2)

    manager.leave(2)

    with pytest.raises(ValueError, match ="Invalid Request! No user of such ID"):
        manager.cancel(1, 2)

def test_info_non_existent_token(manager):
    with pytest.raises(ValueError, match ="Invalid Request! No user of such ID"):
        manager.get_info('T-0', 2)

  

def test_tier_isolation(manager):
    tokens: list[Token] =[]

    for i in range(3):
        token = Token("Guest")
        tokens.append(token)
        manager.join(token, i)

    assert [tokens[0].display_id, tokens[1].display_id, tokens[2].display_id] == ["T-1", "T-2", "T-3"]
    assert [tokens[0].pos, tokens[1].pos, tokens[2].pos] == [0,0,0]

    manager.leave(1)

    assert manager.get_length(0) == 1
    assert manager.get_length(1) == 0
    assert manager.get_length(2) == 1
    assert manager.queues[0].queue == [tokens[0]]
    assert manager.queues[2].queue == [tokens[2]]

def test_diff_tier_cancel(manager):
    token = Token("Guest")
    manager.join(token,0)

    with pytest.raises(ValueError, match="Invalid Request! No user of such ID"):
        manager.cancel(token.id, 2)

    with pytest.raises(ValueError, match="Invalid Request! No user of such ID"):
        manager.get_info(token.display_id, 2)

def test_tier_persistence(manager):
    tokens: list[Token] = []
    for i in range(3):
        token = Token("Guest")
        tokens.append(token)
        manager.join(token, i)

    manager.cancel(tokens[1].id, 1)

    reloaded = TokenManager("temp_tokens.db")
    reloaded.start_queue()

    assert reloaded.queues[0].queue[0].id == tokens[0].id
    assert reloaded.queues[2].queue[0].id == tokens[2].id
    assert reloaded.get_length(1) == 0

def test_multi_token_join_together(manager):
    def join(_):
        token = Token("Guest")
        manager.join(token, 2)

        return token

    with ThreadPoolExecutor(max_workers = 50) as pool:
        tokens = list(pool.map(join, range(100)))

    disp_ids = [t.display_id for t in tokens]
    positions = [t.pos for t in manager.queues[2].queue]

    assert len(set(disp_ids)) == 100
    assert positions == list(range(100))
    assert manager.queues[2].get_length() == 100  

def test_multi_tier_concurrent_join(manager):
    def join(i):
        tier = i % 3
        token = Token("Guest")
        manager.join(token, tier)
        return tier, token

    with ThreadPoolExecutor(max_workers=50) as pool:
        results = list(pool.map(join, range(99))) 

    disp_ids = [t.display_id for _, t in results]

    assert len(set(disp_ids)) == 99

    for tier in (0, 1, 2):
        expected_ids = {t.id for tr, t in results if tr == tier}
        actual_queue = manager.queues[tier].queue

        assert manager.get_length(tier) == 33
        assert {t.id for t in actual_queue} == expected_ids
        assert [t.pos for t in actual_queue] == list(range(33))