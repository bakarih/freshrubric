import pytest

from freshrubric.retrieve.fit import fits, levels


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
        ("AI/ML Engineer", "Applied AI Engineer"),
        ("AI/ML Engineer", "Machine Learning Engineer, Ads"),
        ("Senior UX/UI/Visual Designer", "Visual Designer"),
        ("Sales / Account Manager", "Account Manager"),
        ("Software Engineer / Developer", "Software Engineer"),
        ("Research Engineer/Research Scientist", "Research Scientist, Safety"),
        ("Data Scientist - Growth", "Data Scientist"),
        ("General Counsel (Privacy)", "Associate General Counsel"),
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
        ("AI/ML Engineer", "AI Policy Counsel"),
        ("AI/ML Engineer", "Account Executive, AI"),
        ("UX/UI Designer", "UX Researcher"),
        ("Data/Analytics Engineer", "Data Center Technician"),
        ("Software Engineer / Developer", "Security Engineer"),
        ("Engineering - Backend", "Engineering Manager"),
        ("/", "Chef"),
        ("???", "Chef"),
    ],
)
def test_a_title_for_another_job_does_not_fit(role: str, title: str) -> None:
    assert not fits(role, title)


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("Junior Accountant", {"entry"}),
        ("Data Science Intern", {"entry"}),
        ("Associate Product Manager", {"entry"}),
        ("Accountant", {"mid"}),
        ("Account Executive", {"mid"}),
        ("Chief of Staff", {"mid"}),
        ("Sr. Accountant", {"senior"}),
        ("Staff Engineer", {"staff"}),
        ("Principal Product Manager", {"principal"}),
        ("Product Manager", {"mid", "manager"}),
        ("Senior Product Manager", {"senior", "senior_manager"}),
        ("Head of Finance", {"director"}),
        ("Associate Director, Finance", {"director"}),
        ("Vice President, Finance", {"vp"}),
        ("Chief Financial Officer", {"executive"}),
    ],
)
def test_a_title_says_which_levels_it_could_be(title: str, expected: set[str]) -> None:
    assert levels(title) == expected
