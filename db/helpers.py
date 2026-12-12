import random, string, datetime as dt, sys

random.seed(20261212)
NOW = dt.datetime(2026, 12, 12, 10, 0)
D = dt.date

# ---------------------------------------------------------------- helpers
M_FIRST = ["Jan","Piotr","Krzysztof","Andrzej","Tomasz","Paweł","Michał","Marcin","Jakub","Adam","Łukasz","Mateusz","Kamil","Grzegorz","Rafał","Wojciech","Dawid","Bartosz","Szymon","Filip","Kacper","Marek","Stanisław","Zbigniew","Jerzy"]
F_FIRST = ["Anna","Maria","Katarzyna","Małgorzata","Agnieszka","Barbara","Ewa","Magdalena","Joanna","Aleksandra","Monika","Zofia","Natalia","Karolina","Julia","Marta","Beata","Dorota","Paulina","Weronika","Hanna","Alicja","Ewelina","Iwona","Renata"]
SURN = [("Kowalski","Kowalska"),("Nowak","Nowak"),("Wiśniewski","Wiśniewska"),("Wójcik","Wójcik"),("Kowalczyk","Kowalczyk"),("Kamiński","Kamińska"),("Lewandowski","Lewandowska"),("Zieliński","Zielińska"),("Szymański","Szymańska"),("Woźniak","Woźniak"),("Dąbrowski","Dąbrowska"),("Kozłowski","Kozłowska"),("Jankowski","Jankowska"),("Mazur","Mazur"),("Kwiatkowski","Kwiatkowska"),("Krawczyk","Krawczyk"),("Piotrowski","Piotrowska"),("Grabowski","Grabowska"),("Nowakowski","Nowakowska"),("Pawłowski","Pawłowska"),("Michalski","Michalska"),("Król","Król"),("Wieczorek","Wieczorek"),("Jabłoński","Jabłońska"),("Wróbel","Wróbel"),("Majewski","Majewska"),("Olszewski","Olszewska"),("Stępień","Stępień"),("Malinowski","Malinowska"),("Jaworski","Jaworska"),("Adamczyk","Adamczyk"),("Dudek","Dudek"),("Nowicki","Nowicka"),("Pawlak","Pawlak"),("Górski","Górska"),("Witkowski","Witkowska"),("Walczak","Walczak"),("Sikora","Sikora"),("Baran","Baran"),("Rutkowski","Rutkowska"),("Michalak","Michalak"),("Szewczyk","Szewczyk"),("Ostrowski","Ostrowska"),("Tomaszewski","Tomaszewska"),("Pietrzak","Pietrzak"),("Marciniak","Marciniak"),("Wróblewski","Wróblewska"),("Zalewski","Zalewska"),("Jakubowski","Jakubowska"),("Jasiński","Jasińska")]
STREETS_N = ["ul. Śnieżna","ul. Mroźna","ul. Saneczkowa","ul. Bałwankowa","ul. Choinkowa","ul. Gwiazdkowa","ul. Reniferowa","ul. Szronowa","al. Zorzy Polarnej","ul. Lodowa"]
STREETS_S = ["ul. Piernikowa","ul. Kolędowa","ul. Jemiołowa","ul. Opłatkowa","ul. Prezentowa","ul. Sopelkowa","ul. Kominkowa","ul. Dzwonkowa","al. Mikołajkowa","ul. Kuligowa"]
CITY = "Zimowo"

def rand_date(a, b):
    return a + dt.timedelta(days=random.randint(0, (b - a).days))
def rand_dt(a, b):
    s = int((b - a).total_seconds())
    return (a + dt.timedelta(seconds=random.randint(0, s))).replace(microsecond=0)

def pesel(birth, male):
    y, m, d = birth.year, birth.month, birth.day
    if y >= 2000: m += 20
    base = f"{y%100:02d}{m:02d}{d:02d}{random.randint(0,999):03d}"
    g = random.choice([1,3,5,7,9]) if male else random.choice([0,2,4,6,8])
    base += str(g)
    w = [1,3,7,9,1,3,7,9,1,3]
    s = sum(int(c)*w[i] for i, c in enumerate(base))
    return base + str((10 - s % 10) % 10)

def dowod():
    letters = "".join(random.choice("ABCDEFGHJKLMNPRSTUWXYZ") for _ in range(3))
    digs = [random.randint(0,9) for _ in range(5)]
    vals = [ord(c)-55 for c in letters]
    w = [7,3,1,7,3,1,7,3]
    s = sum(v*w[i] for i, v in enumerate(vals + digs))
    return f"{letters}{s%10}{''.join(map(str,digs))}"

def iban():
    acct = "1090" + "".join(str(random.randint(0,9)) for _ in range(20))  # fikcyjny bank
    num = int(acct + "252100")  # P=25 L=21 00
    chk = 98 - num % 97
    a = f"PL{chk:02d}{acct}"
    return " ".join(a[i:i+4] for i in range(0, len(a), 4))

def phone():
    return f"+48 5{random.randint(0,99):02d} {random.randint(0,999):03d} {random.randint(0,999):03d}"

def bcrypt_fake():
    al = string.ascii_letters + string.digits + "./"
    return "$2b$12$" + "".join(random.choice(al) for _ in range(53))

def strip_pl(s):
    t = str.maketrans("ąćęłńóśźżĄĆĘŁŃÓŚŹŻ", "acelnoszzACELNOSZZ")
    return s.translate(t).lower()

def plate(unit):
    pre = "ZIN" if unit == 1 else "ZIS"
    return f"{pre} {random.randint(10000,99999)}" if random.random() < .6 else f"{pre} {random.randint(100,999)}{random.choice('ABCDEFGHJKLMNPRSTUWXY')}{random.choice('ABCDEFGHJKLMNPRSTUWXY')}"

def vin():
    al = "ABCDEFGHJKLMNPRSTUVWXYZ0123456789"
    return "".join(random.choice(al) for _ in range(17))

def address(unit):
    st = random.choice(STREETS_N if unit == 1 else STREETS_S)
    nr = f"{random.randint(1,120)}"
    if random.random() < .6: nr += f"/{random.randint(1,60)}"
    pc = f"{99 if unit==1 else 98}-{random.randint(100,999)}"
    return st + " " + nr, pc

