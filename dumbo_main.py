# name=str

# def here(a:name,b:name) -> name:
#     return a+b

# print(here('Pratik','Pokharel'))

#dictionary doubts

# dict1 = {'a': 1, 'b': 2}
# dict2 = {'b': 3, 'c': 4}

# print(list([dict1]))
# print(list([dict1, dict2]))

# learning pydantic

from pydantic import BaseModel, ValidationError
class User(BaseModel):
    name: str
    age:int
    email:str

user1=User(name='Prat',age=23,email='prat@example.com')
print(user1)


try:
    user2=User(name=23,age='prat',email='invalid_email')
except ValidationError as e:
    print(e)
