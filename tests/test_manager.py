import pytest
import time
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
    tokens: list[Token] = []

    for i in range(5):
        token = Token("Guest")
        tokens.append(token)
        manager.join(token, 2)

    assert [tokens[i].id for i in range(5)] == [1,2,3,4,5]
    assert [tokens[i].display_id for i in range(5)] == ['T-1', 'T-2', 'T-3', 'T-4', 'T-5']
    assert tokens[3].status == "Waiting"
    assert len(set(tokens[i].status for i in range(3))) == 1
    assert tokens[3].pos == 0
    assert manager.service_queue == [tokens[0], tokens[1], tokens[2]]
    assert manager.queues[2].queue == [tokens[3], tokens[4]]
    assert manager.get_length(2) == 2

def test_leave(manager):
    tokens: list[Token] =[]

    for i in range(5):
        token = Token("Guest")
        tokens.append(token)
        manager.join(token, 2)

    manager.leave()
    assert manager.service_queue[0] == tokens[1]
    assert manager.service_queue[-1] == tokens[3]
    assert manager.get_length(2) == 1

    manager.leave()
    assert manager.get_length(2) == 0
    assert manager.service_queue == [tokens[2], tokens[3], tokens[4]]
    assert tokens[2].pos == 0
    assert tokens[2].status == "In Service"

def test_leave_more_than_tokens(manager):
    for i in range(2):
        token = Token("Guest")
        manager.join(token, 2)

    manager.leave()
    manager.leave()
    
    with pytest.raises(IndexError, match="Invalid Request! Queue is Empty!"):
        manager.leave()

def test_cancel(manager):
    tokens: list[Token] =[]

    for i in range(6):
        token = Token("Guest")
        tokens.append(token)
        manager.join(token, 2)

    manager.cancel(tokens[4].id, 2)

    assert manager.queues[2].queue == [tokens[3], tokens[5]]

def test_cancel_service_token(manager): 
    tokens: list[Token] =[]

    for i in range(5):
        token = Token("Guest")
        tokens.append(token)
        manager.join(token, 2)

    manager.cancel(tokens[3].id, 2)

    assert manager.queues[2].queue == [tokens[4]]
    assert tokens[1].status == "In Service"
    assert tokens[4].status == "Waiting"

def test_cancel_non_existent_token(manager):
    for i in range(5):
        token = Token("Guest")
        manager.join(token, 2)

    with pytest.raises(ValueError, match ="Invalid Request! No user of such ID"):
        manager.cancel(6, 2)

def test_info_non_existent_token(manager):
    with pytest.raises(ValueError, match ="Invalid Request! No user of such ID"):
        manager.get_info('T-0', 2)

  
def test_tier_isolation(manager):
    tokens: list[Token] =[]

    for i in range(3, 9):
        token = Token("Guest")
        tokens.append(token)
        manager.join(token, i%3)


    assert manager.service_queue == [tokens[0], tokens[1], tokens[2]]
    assert [tokens[0].display_id, tokens[1].display_id, tokens[2].display_id] == ["T-1", "T-2", "T-3"]
    assert [tokens[3].pos, tokens[4].pos, tokens[5].pos] == [0,0,0]

    # manager.leave()

    # assert manager.get_length(0) == 1
    # assert manager.get_length(1) == 0
    # assert manager.get_length(2) == 1
    # assert manager.queues[0].queue == [tokens[0]]
    # assert manager.queues[2].queue == [tokens[2]]

def test_diff_tier_cancel(manager):
    token = Token("Guest")
    manager.join(token,0)

    with pytest.raises(ValueError, match="Invalid Request! No user of such ID"):
        manager.cancel(token.id, 2)

    with pytest.raises(ValueError, match="Invalid Request! No user of such ID"):
        manager.get_info(token.display_id, 2)

def test_tier_persistence(manager):
    tokens: list[Token] = []
    for i in range(3,9):
        token = Token("Guest")
        tokens.append(token)
        manager.join(token, i%3)

    manager.cancel(tokens[4].id, 1)

    reloaded = TokenManager("temp_tokens.db")
    reloaded.start_queue()

    assert reloaded.queues[0].queue[0].id == tokens[3].id
    assert reloaded.queues[2].queue[0].id == tokens[5].id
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
    assert len(manager.service_queue) == 3
    assert positions == list(range(97))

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
        expected_ids = [t.id for tr, t in results if tr == tier]
        actual_queue = manager.queues[tier].queue

        assert manager.get_length(tier) == 32
        assert [tier+1]+[t.id for t in actual_queue] == expected_ids
        assert [t.pos for t in actual_queue] == list(range(len(actual_queue)))

def test_autopromote(manager):
    tokens: list[Token] = []

    for i in range(8,2, -1):
        token = Token("Guest")
        tokens.append(token)
        manager.join(token, i%3)

    assert manager.service_queue == [tokens[2], tokens[0], tokens[1]]
    assert manager.get_length(0) == 1
    assert manager.get_length(1) == 1
    assert manager.get_length(2) == 1

def test_wrr_ratio_full(manager):
    for i in range(3):
        token = Token("Guest")
        manager.join(token, 1)

    tokens: list[Token] = []

    for i in range(4):
        token =  Token("Guest")
        tokens.append(token)
        manager.join(token, 0)

    token = Token("Guest")
    tokens.append(token)
    manager.join(token, 1)

    assert len(manager.service_queue) == 3
    assert manager.get_length(0) == 4
    assert manager.get_length(1) == 1

    for i in range(3):
        manager.leave()

    assert manager.service_queue[0] == tokens[2]

    for i in range(2):
        manager.leave()

    assert manager.service_queue[-1] == tokens[4]

def test_wrr_ratio_half(manager):
    for i in range(3):
        token = Token("Guest")
        manager.join(token, 1)

    tokens: list[Token] = []

    for i in range(2):
        token =  Token("Guest")
        tokens.append(token)
        manager.join(token, 0)

    token = Token("Guest")
    tokens.append(token)
    manager.join(token, 1)

    for i in range(3):
        manager.leave()

    assert manager.service_queue[-1] == tokens[2]

    token = Token("Guest")
    tokens.append(token)
    manager.join(token, 1)

    for i in range(3):
        token = Token("Guest")
        tokens.append(token)
        manager.join(token, 0)

    for i in range(3):
        manager.leave()

    # Implies logic is flawed Pos 2 and 3 are starved despite 0 being Qo
    assert manager.service_queue[0] == tokens[6] 
    assert manager.service_queue[2] == tokens[2]

def test_wrr_with_empty_queue(manager):

    tokens = [Token("Guest") for i in range(5)]
    for t in tokens:
        manager.join(t,0)

    assert manager.current_wrr == 0
    assert manager.service_queue == [tokens[2], tokens[1], tokens[0]]

    manager.leave()
    assert manager.current_wrr == 1
    assert manager.service_queue == [tokens[3], tokens[1], tokens[0]]

    manager.leave()
    assert manager.current_wrr == 0
    assert manager.service_queue == [tokens[4], tokens[1], tokens[0]]

def test_tie_break(manager):
    for i in range(3):
        token = Token("Guest")
        manager.join(token, 1)

    t1 = Token("Guest")
    t2 = Token("Guest")

    now = int(time.time())

    manager.join(t1, 1)
    manager.join(t2, 2)
    t1.issued_at = now
    t2.issued_at = now - (manager.deadlines[1]*60) - 20

    manager.leave()

    assert manager.get_length(1) == 1
    assert manager.get_length(2) == 0
    assert manager.service_queue[-1] == t2

def test_q0_bypasses(manager):
    tokens = [Token("Guest") for i in range(5)]
    for t in tokens:
        manager.join(t, 2)

    q0_token = Token("Guest")
    manager.join(q0_token, 0)

    manager.leave()

    assert manager.service_queue == [q0_token, tokens[1], tokens[2]]
    assert manager.get_length(2) == 2

# def test_service_persistence(manager):
#     tokens = [Token("Guest") for i in range(5)]
#     for t in tokens:
#         manager.join(t, 0)
        
#     manager.leave()

#     reloaded = TokenManager("temp_tokens.db")
#     reloaded.start_queue()

#     assert [t.id for t in reloaded.service_queue] == [tokens[3].id, tokens[1].id, tokens[0].id]
