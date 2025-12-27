# main.py
from fastapi import FastAPI, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List, Optional
from pydantic import BaseModel, EmailStr
from sqlalchemy import func
import models
from database import engine, get_db

# створення таблиць
models.Base.metadata.create_all(bind=engine)

app = FastAPI(title="Student Management API")

# Pydantic схеми
class CourseCreate(BaseModel):
    name: str
    credits: Optional[int] = 0

class CourseResponse(BaseModel):
    id: int
    name: str
    credits: int

    class Config:
        orm_mode = True

class StudentCreate(BaseModel):
    name: str
    group: str
    grade: float
    email: EmailStr

class StudentResponse(BaseModel):
    id: int
    name: str
    group: str
    grade: float
    email: str
    courses: Optional[List[CourseResponse]] = []

    class Config:
        orm_mode = True

class StudentUpdate(BaseModel):
    name: Optional[str] = None
    group: Optional[str] = None
    grade: Optional[float] = None
    email: Optional[EmailStr] = None

class GradeUpdate(BaseModel):
    student_id: int
    new_grade: float

# CREATE - додати студента
@app.post("/students/", response_model=StudentResponse)
def create_student(student: StudentCreate, db: Session = Depends(get_db)):
    existing = db.query(models.Student).filter(models.Student.email == student.email).first()
    if existing:
        raise HTTPException(status_code=400, detail="Email вже зареєстровано")
    new_student = models.Student(
        name=student.name,
        group=student.group,
        grade=student.grade,
        email=student.email
    )
    db.add(new_student)
    db.commit()
    db.refresh(new_student)
    return new_student

# READ - усі студенти
@app.get("/students/", response_model=List[StudentResponse])
def get_all_students(db: Session = Depends(get_db)):
    return db.query(models.Student).all()

# READ - студент по id
@app.get("/students/{student_id}", response_model=StudentResponse)
def get_student(student_id: int, db: Session = Depends(get_db)):
    student = db.query(models.Student).filter(models.Student.id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Студента не знайдено")
    return student

# UPDATE - повне оновлення (PUT)
@app.put("/students/{student_id}", response_model=StudentResponse)
def update_student(student_id: int, student_update: StudentCreate, db: Session = Depends(get_db)):
    student = db.query(models.Student).filter(models.Student.id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Студента не знайдено")
    # Перевірка унікальності email (якщо змінюється)
    if student.email != student_update.email:
        if db.query(models.Student).filter(models.Student.email == student_update.email).first():
            raise HTTPException(status_code=400, detail="Email вже використовується іншим студентом")
    student.name = student_update.name
    student.group = student_update.group
    student.grade = student_update.grade
    student.email = student_update.email
    db.commit()
    db.refresh(student)
    return student

# PARTIAL UPDATE - PATCH
@app.patch("/students/{student_id}", response_model=StudentResponse)
def partial_update_student(student_id: int, student_update: StudentUpdate, db: Session = Depends(get_db)):
    student = db.query(models.Student).filter(models.Student.id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Студента не знайдено")
    if student_update.email is not None and student_update.email != student.email:
        if db.query(models.Student).filter(models.Student.email == student_update.email).first():
            raise HTTPException(status_code=400, detail="Email вже використовується іншим студентом")
    if student_update.name is not None:
        student.name = student_update.name
    if student_update.group is not None:
        student.group = student_update.group
    if student_update.grade is not None:
        student.grade = student_update.grade
    if student_update.email is not None:
        student.email = student_update.email
    db.commit()
    db.refresh(student)
    return student

# DELETE
@app.delete("/students/{student_id}")
def delete_student(student_id: int, db: Session = Depends(get_db)):
    student = db.query(models.Student).filter(models.Student.id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Студента не знайдено")
    name = student.name
    db.delete(student)
    db.commit()
    return {"message": f"Студента {name} видалено"}

# Пошук за групою
@app.get("/students/group/{group_name}", response_model=List[StudentResponse])
def get_students_by_group(group_name: str, db: Session = Depends(get_db)):
    return db.query(models.Student).filter(models.Student.group == group_name).all()

# Пошук по мінімальній оцінці
@app.get("/students/grade/above/{min_grade}", response_model=List[StudentResponse])
def get_students_above_grade(min_grade: float, db: Session = Depends(get_db)):
    return db.query(models.Student).filter(models.Student.grade >= min_grade).all()

# Пошук за ім'ям (частково)
@app.get("/students/search/{name}", response_model=List[StudentResponse])
def search_students_by_name(name: str, db: Session = Depends(get_db)):
    return db.query(models.Student).filter(models.Student.name.contains(name)).all()

# Статистика по групах
@app.get("/statistics/groups")
def get_group_statistics(db: Session = Depends(get_db)):
    stats = db.query(
        models.Student.group,
        func.count(models.Student.id).label("student_count"),
        func.avg(models.Student.grade).label("average_grade"),
        func.max(models.Student.grade).label("max_grade"),
        func.min(models.Student.grade).label("min_grade")
    ).group_by(models.Student.group).all()

    result = []
    for s in stats:
        result.append({
            "group": s.group,
            "student_count": s.student_count,
            "average_grade": round(s.average_grade or 0, 2),
            "max_grade": s.max_grade,
            "min_grade": s.min_grade
        })
    return result

# Масове оновлення оцінок (транзакція)
@app.post("/students/bulk-update-grades")
def bulk_update_grades(updates: List[GradeUpdate], db: Session = Depends(get_db)):
    try:
        updated = 0
        for u in updates:
            student = db.query(models.Student).filter(models.Student.id == u.student_id).first()
            if student:
                student.grade = u.new_grade
                updated += 1
        db.commit()
        return {"message": f"Оновлено {updated} запис(ів)"}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Помилка: {str(e)}")

# Курси: CRUD для Course (додатково)
@app.post("/courses/", response_model=CourseResponse)
def create_course(course: CourseCreate, db: Session = Depends(get_db)):
    new_course = models.Course(name=course.name, credits=course.credits)
    db.add(new_course)
    db.commit()
    db.refresh(new_course)
    return new_course

@app.get("/courses/", response_model=List[CourseResponse])
def list_courses(db: Session = Depends(get_db)):
    return db.query(models.Course).all()

# Додати студента на курс
@app.post("/courses/{course_id}/add-student/{student_id}")
def add_student_to_course(course_id: int, student_id: int, db: Session = Depends(get_db)):
    course = db.query(models.Course).filter(models.Course.id == course_id).first()
    student = db.query(models.Student).filter(models.Student.id == student_id).first()
    if not course or not student:
        raise HTTPException(status_code=404, detail="Курс або студент не знайдені")
    if student in course.students:
        return {"message": "Студент вже записаний на курс"}
    course.students.append(student)
    db.commit()
    return {"message": f"Студента {student.name} додано до курсу {course.name}"}

# Видалити студента з курсу
@app.post("/courses/{course_id}/remove-student/{student_id}")
def remove_student_from_course(course_id: int, student_id: int, db: Session = Depends(get_db)):
    course = db.query(models.Course).filter(models.Course.id == course_id).first()
    student = db.query(models.Student).filter(models.Student.id == student_id).first()
    if not course or not student:
        raise HTTPException(status_code=404, detail="Курс або студент не знайдені")
    if student not in course.students:
        return {"message": "Студент не записаний на цей курс"}
    course.students.remove(student)
    db.commit()
    return {"message": f"Студента {student.name} видалено з курсу {course.name}"}
