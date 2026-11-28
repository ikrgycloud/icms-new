from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from app import make_app, Base, User, ph, uid

def test_group_isolation(tmp_path):
    app=make_app('sqlite:///'+str(tmp_path/'test.db'))
    Base.metadata.create_all(app.state.engine)
    pw='test-password-123456'
    with Session(app.state.engine) as s:
        s.add(User(id=uid(),username='root',password_hash=ph.hash(pw),role='platform_admin',group_id=None)); s.commit()
    c=TestClient(app); root=('root',pw)
    assert c.get('/groups').status_code==401
    a=c.post('/groups',json={'name':'Alpha'},auth=root); assert a.status_code==201
    b=c.post('/groups',json={'name':'Beta'},auth=root); assert b.status_code==201
    aid,bid=a.json()['id'],b.json()['id']
    for gid,name in [(aid,'alice'),(bid,'bob')]:
        assert c.post(f'/groups/{gid}/admins',json={'username':name,'password':pw},auth=root).status_code==201
    alice=('alice',pw); bob=('bob',pw)
    assert c.post(f'/groups/{aid}/institutions',json={'name':'College A'},auth=alice).status_code==201
    assert c.post(f'/groups/{bid}/institutions',json={'name':'College B'},auth=bob).status_code==201
    assert c.get(f'/groups/{bid}/institutions',auth=alice).status_code==404
    assert c.post(f'/groups/{bid}/institutions',json={'name':'Unauthorized'},auth=alice).status_code==404
    assert c.get('/groups',auth=alice).json()==[a.json()]
    assert len(c.get(f'/groups/{aid}/institutions',auth=alice).json())==1
    assert c.post('/groups',json={'name':'Unauthorized'},auth=alice).status_code==403
    assert c.get(f'/groups/{aid}/institutions',auth=('alice','incorrect')).status_code==401
