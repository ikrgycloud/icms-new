"""Group-scoped campus, department and program registry."""
from fastapi import Depends, HTTPException
from sqlalchemy import String, ForeignKey, UniqueConstraint, select
from sqlalchemy.orm import Mapped, mapped_column, Session
from app import Base, Institution, User, NameInput, uid

class Campus(Base):
    __tablename__ = 'campuses'
    __table_args__ = (UniqueConstraint('institution_id','name'),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    institution_id: Mapped[str] = mapped_column(ForeignKey('institutions.id'), index=True)
    name: Mapped[str] = mapped_column(String(200))
class Department(Base):
    __tablename__ = 'departments'
    __table_args__ = (UniqueConstraint('campus_id','name'),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    campus_id: Mapped[str] = mapped_column(ForeignKey('campuses.id'), index=True)
    name: Mapped[str] = mapped_column(String(200))
class Program(Base):
    __tablename__ = 'programs'
    __table_args__ = (UniqueConstraint('department_id','name'),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    department_id: Mapped[str] = mapped_column(ForeignKey('departments.id'), index=True)
    name: Mapped[str] = mapped_column(String(200))

def register(app, db, actor, group_access, audit, commit):
    def institution(s, group_id, institution_id, user):
        group_access(group_id,user)
        row=s.scalar(select(Institution).where(Institution.id==institution_id, Institution.group_id==group_id))
        if not row: raise HTTPException(404,'Institution not found')
        return row
    def campus(s, group_id, campus_id, user):
        group_access(group_id,user)
        row=s.scalar(select(Campus).join(Institution).where(Campus.id==campus_id,Institution.group_id==group_id))
        if not row: raise HTTPException(404,'Campus not found')
        return row
    def department(s, group_id, department_id, user):
        group_access(group_id,user)
        row=s.scalar(select(Department).join(Campus).join(Institution).where(Department.id==department_id,Institution.group_id==group_id))
        if not row: raise HTTPException(404,'Department not found')
        return row
    def mount(path, model, field, parent, action):
        def listing(group_id:str, parent_id:str, offset:int=0, user:User=Depends(actor), s:Session=Depends(db)):
            parent(s,group_id,parent_id,user)
            if offset<0: raise HTTPException(422,'Invalid offset')
            rows=s.scalars(select(model).where(getattr(model,field)==parent_id).order_by(model.name,model.id).offset(offset).limit(100))
            return [{'id':r.id,'name':r.name} for r in rows]
        def creating(group_id:str, parent_id:str, body:NameInput, user:User=Depends(actor), s:Session=Depends(db)):
            parent(s,group_id,parent_id,user)
            row=model(id=uid(),name=body.name,**{field:parent_id})
            s.add(row); audit(s,user,group_id,action,row.id); commit(s)
            return {'id':row.id,'name':row.name}
        app.add_api_route(path,listing,methods=['GET'],name=action+'.list',operation_id=action.replace('.','_')+'_list')
        app.add_api_route(path,creating,methods=['POST'],status_code=201,name=action,operation_id=action.replace('.','_'))
    mount('/groups/{group_id}/institutions/{parent_id}/campuses',Campus,'institution_id',institution,'campus.create')
    mount('/groups/{group_id}/campuses/{parent_id}/departments',Department,'campus_id',campus,'department.create')
    mount('/groups/{group_id}/departments/{parent_id}/programs',Program,'department_id',department,'program.create')
