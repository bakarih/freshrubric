import pytest

from freshrubric.retrieve.fit import fits, seniority


@pytest.mark.parametrize(
    ("role", "title"),
    [
        ("Customer Success Manager", "Senior Customer Success Manager"),
        ("Customer Success Manager", "Customer Success Lead"),
        ("CSM", "Customer Success Manager, Enterprise"),
        ("Senior Backend Engineer", "Software Engineer, Backend"),
        ("Senior Backend Engineer", "Back-End Developer"),
        ("Full Stack Software Engineer", "Full-Stack Engineer (Payments)"),
        ("Software Engineer", "Staff Software Engineer - Billing"),
        ("Engineering Manager", "Manager, Engineering"),
        ("Head of Engineering", "Director of Engineering"),
        ("VP of Sales", "Head of Sales, EMEA"),
        ("Machine Learning Engineer", "ML Engineer"),
        ("SDR", "Sales Development Representative"),
        ("Account Executive, Healthcare", "Enterprise Account Executive"),
        ("Engineer (Security)", "Application Security Engineer"),
        ("Chief of Staff", "Chief of Staff to the CEO"),
        ("Team Lead", "Team Manager"),
        ("Senior", "Senior Designer"),
        ("Product Design Intern", "Product Design Internship"),
        ("Operations Manager", "Operation Manager"),
        ("Frontend Engineer", "Staff Software Engineer, Frontend (Consumer)"),
        ("Customer Success Manager", "Senior Manager, Customer Success"),
        ("AI Engineer", "Member of Technical Staff (AI Engineer, Search)"),
        ("Data Analyst", "Technical Analyst, Data"),
    ],
)
def test_a_title_for_the_same_job_fits(role: str, title: str) -> None:
    assert fits(role, title)


@pytest.mark.parametrize(
    ("role", "title"),
    [
        ("Registered Nurse", "Account Executive"),
        ("Registered Nurse", "Registered Agent Specialist"),
        ("Product Manager", "Product Marketing Manager"),
        ("Product Manager", "Product Designer"),
        ("Customer Success Manager", "Customer Support Manager"),
        ("Backend Engineer", "Backend Engineering Manager"),
        ("Software Engineer", "Sales Engineer"),
        ("Data Scientist", "Data Engineer"),
        ("Data Scientist", "Data Scientist Intern"),
        ("Chef", "Chief of Staff"),
        ("Product Manager", "Director, Product Design"),
        ("Product Manager", "Technical Program Manager, Product Lifecycle"),
        ("Office Manager", "Engagement Manager, Office of the CRO"),
        ("Data Engineer", "Solutions Engineer, Data & AI"),
        ("AI Engineer", "Hardware Design Engineer, AI for Chip Design"),
        ("???", "Chef"),
    ],
)
def test_a_title_for_another_job_does_not_fit(role: str, title: str) -> None:
    assert not fits(role, title)


@pytest.mark.parametrize(
    ("title", "level"),
    [
        ("Junior Accountant", "entry"),
        ("Data Science Intern", "entry"),
        ("Accountant", "mid"),
        ("Sr. Accountant", "senior"),
        ("Staff Engineer", "staff"),
        ("Principal Engineer", "principal"),
        ("Engineering Manager", "manager"),
        ("Senior Manager, Finance", "senior_manager"),
        ("Head of Finance", "director"),
        ("Senior Director, Finance", "director"),
        ("Vice President, Finance", "vp"),
        ("Chief Financial Officer", "executive"),
        ("Chief of Staff", "mid"),
        ("Account Executive", "mid"),
    ],
)
def test_a_title_says_how_senior_it_is(title: str, level: str) -> None:
    assert seniority(title) == level
