from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from app import make_app, Base, User, ph, uid

def test_hierarchy_and_foreign_parent(tmp_path):
    app=make_app('sqlite:///'+str(tmp_path/'hierarchy.db'))
    Base.metadata.create_all(app.state.engine)
    pw='test-password-123456'
    with Session(app.state.engine) as s:
        s.add(User(id=uid(),username='root',password_hash=ph.hash(pw),role='platform_admin',group_id=None)); s.commit()
    c=TestClient(app)
    def add(path,name,auth):
        r=c.post(path,json={'name':name},auth=auth); assert r.status_code==201,r.text
        return r.json()['id']
    a=add('/groups','A',('root',pw)); b=add('/groups','B',('root',pw))
    for g,u in [(a,'alice'),(b,'bob')]:
        assert c.post(f'/groups/{g}/admins',json={'username':u,'password':pw},auth=('root',pw)).status_code==201
    alice=('alice',pw); bob=('bob',pw)
    i=add(f'/groups/{a}/institutions','College',alice)
    campus=add(f'/groups/{a}/institutions/{i}/campuses','Main',alice)
    dept=add(f'/groups/{a}/campuses/{campus}/departments','Engineering',alice)
    path=f'/groups/{a}/departments/{dept}/programs'
    program=add(path,'BTech',alice)
    assert c.get(path,auth=alice).json()==[{'id':program,'name':'BTech'}]
    assert c.post(path,json={'name':'BTech'},auth=alice).status_code==409
    for path in [f'/groups/{b}/institutions/{i}/campuses',f'/groups/{b}/campuses/{campus}/departments',f'/groups/{b}/departments/{dept}/programs']:
        assert c.get(path,auth=bob).status_code==404
        assert c.post(path,json={'name':'Forbidden'},auth=bob).status_code==404
