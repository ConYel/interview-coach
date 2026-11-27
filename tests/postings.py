# Copyright 2026 Konstantinos Geles
# SPDX-License-Identifier: Apache-2.0
from interview_coach.session import JobPosting

ENGLISH = JobPosting("""\
Library Programme Coordinator, Northfield Public Library (invented posting)

About us
Northfield Public Library serves a town of forty thousand people. We run a
main library, two small branches and a mobile library that visits villages
every week. Our team of twenty staff and sixty volunteers believes that a
library is a place for everyone, and we want our programmes to show it.

The role
We are looking for a Programme Coordinator to plan, run and improve the events
that bring people into our buildings. You will work with the Head of Services
and with local schools, charities and businesses. This is a full-time,
permanent role based at the main library, with some evening and Saturday work.

What you will do
- Plan a yearly calendar of events for children, adults and older readers.
- Recruit, train and schedule the volunteers who help at each event.
- Manage a programme budget and report on how it is spent.
- Collect feedback from visitors and use it to decide what to change.
- Write short updates for our website, newsletter and social media.
- Make sure every event is safe and open to people with disabilities.

What we are looking for
- Experience organising events, projects or activities for the public.
- Clear written and spoken English, and the confidence to speak to groups.
- Good planning skills: you can keep several deadlines in view at once.
- A friendly, patient way of working with volunteers and partners.
- Basic skills with spreadsheets and email.
It would be good if you have worked in a library, school or charity, but this
is not required. We will train the right person.

What we offer
A salary of 28,000 to 31,000 per year, 28 days of holiday plus public
holidays, a pension scheme and paid training. To apply, send your CV and a
short letter that tells us about one event you are proud of. The closing date
is 15 January.
""")

FRENCH = JobPosting("""\
Coordinateur ou coordinatrice des animations, Médiathèque de Champvert
(offre inventée)

Qui sommes-nous
La médiathèque de Champvert accueille chaque année plus de cent mille
visiteurs. Elle comprend un bâtiment principal, deux annexes de quartier et un
bibliobus qui se rend chaque semaine dans les villages voisins. Notre équipe
compte vingt agents et une soixantaine de bénévoles.

Le poste
Nous recherchons une personne chargée de concevoir, organiser et évaluer les
animations proposées au public. Rattachée à la direction des services, elle
travaillera avec les écoles, les associations et les entreprises du
territoire. Le poste est à temps plein, basé au bâtiment principal, avec
quelques soirées et samedis travaillés.

Missions
- Construire un programme annuel d'animations pour les enfants, les adultes et
  les seniors.
- Recruter, former et planifier les bénévoles présents lors des événements.
- Suivre le budget des animations et rendre compte de son utilisation.
- Recueillir l'avis des visiteurs et ajuster le programme en conséquence.
- Rédiger de courtes actualités pour le site, la lettre d'information et les
  réseaux sociaux.
- Veiller à la sécurité et à l'accessibilité de chaque événement.

Profil recherché
- Expérience dans l'organisation d'événements ou de projets culturels.
- Aisance à l'écrit comme à l'oral, y compris devant un groupe.
- Sens de l'organisation et capacité à tenir plusieurs échéances.
- Goût du travail en équipe avec des bénévoles et des partenaires.
- Maîtrise des outils bureautiques courants.
Une expérience en bibliothèque, en école ou en association serait appréciée,
sans être obligatoire. Une formation sera assurée.

Nous offrons
Une rémunération annuelle de 28 000 à 31 000 euros, vingt-huit jours de congés,
une mutuelle et des formations payées. Pour postuler, envoyez votre CV et une
courte lettre décrivant un événement dont vous êtes fier ou fière. Date limite
de candidature : 15 janvier.
""")


def first_words(job_posting: JobPosting, count: int) -> JobPosting:
    return JobPosting(" ".join(job_posting.split()[:count]))
