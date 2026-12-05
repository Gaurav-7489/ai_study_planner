"""Idempotent development seed: demo student + admin, 4 subjects, topics, exams, availability, quizzes.

DEVELOPMENT ONLY. The credentials below are public (they are in the README) and the command refuses to run
when DJANGO_DEBUG is false unless --allow-production is passed explicitly.
"""
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from planner import planning
from planner.models import (Availability, Exam, PlanSummary, Subject, SubjectTemplate, TemplateTopic, Topic)
from planner.timeutil import local_today
from quizzes.models import Question, Quiz

DEMO_STUDENT = {"email": "demo.student@example.com", "password": "DemoStudent#2026", "first_name": "Demo", "last_name": "Student"}
DEMO_ADMIN = {"email": "admin@example.com", "password": "DemoAdmin#2026", "first_name": "Demo", "last_name": "Admin"}

# subject -> (colour, exam offset in days, [(topic, difficulty, minutes, notes)])
SYLLABUS = {
    "Data Structures": ("#4f46e5", 21, [
        ("Arrays and Linked Lists", 2, 90, "Array: a fixed-size collection of elements stored in contiguous memory\nLinked list: a sequence of nodes where each node points to the next"),
        ("Stacks and Queues", 3, 90, "Stack: a last-in first-out (LIFO) structure\nQueue: a first-in first-out (FIFO) structure"),
        ("Trees and Binary Search Trees", 4, 150, "Binary tree: a tree in which every node has at most two children\nBST: a binary tree where left child < node < right child"),
        ("Graphs and Traversals", 5, 150, "BFS: visits vertices level by level using a queue\nDFS: explores as deep as possible using a stack or recursion"),
        ("Sorting Algorithms", 3, 120, "Merge sort: divide and conquer with O(n log n) time\nBubble sort: repeatedly swaps adjacent out-of-order elements with O(n^2) time"),
    ]),
    "Database Management": ("#0ea5e9", 28, [
        ("ER Modelling", 2, 75, "Entity: a real-world object that can be distinguished from others\nAttribute: a property that describes an entity"),
        ("Relational Algebra", 4, 120, "Selection: picks rows that satisfy a condition\nProjection: picks specific columns from a relation"),
        ("SQL Queries and Joins", 3, 120, "INNER JOIN: returns rows with matching values in both tables\nLEFT JOIN: returns all rows from the left table plus matches from the right"),
        ("Normalisation", 4, 120, "1NF: every column holds atomic values\n3NF: no non-key attribute depends on another non-key attribute"),
        ("Transactions and ACID", 4, 90, "Atomicity: a transaction is all-or-nothing\nIsolation: concurrent transactions do not interfere with each other"),
    ]),
    "Operating Systems": ("#059669", 35, [
        ("Processes and Threads", 3, 90, "Process: a program in execution with its own address space\nThread: a lightweight unit of execution that shares its process memory"),
        ("CPU Scheduling", 4, 120, "Round robin: each process gets a fixed time slice in turn\nSJF: runs the process with the shortest burst time first"),
        ("Deadlocks", 5, 120, "Deadlock: processes wait forever for resources held by each other\nMutual exclusion: a resource can be used by only one process at a time"),
        ("Memory Management and Paging", 4, 120, "Paging: divides memory into fixed-size pages and frames\nVirtual memory: lets programs use more memory than is physically installed"),
        ("File Systems", 2, 60, "Inode: a structure that stores a file's metadata\nDirectory: a file that maps names to files"),
    ]),
    "Computer Networks": ("#d97706", 42, [
        ("OSI and TCP/IP Models", 2, 75, "OSI model: a seven-layer reference model for network communication\nTCP/IP model: a four-layer practical model used on the internet"),
        ("IP Addressing and Subnetting", 5, 150, "IPv4: a 32-bit address written as four decimal octets\nSubnet mask: separates the network part from the host part of an address"),
        ("Transport Layer: TCP and UDP", 3, 90, "TCP: reliable, connection-oriented, ordered delivery\nUDP: connectionless, low-overhead and unreliable delivery"),
        ("Routing Algorithms", 4, 120, "Distance vector: routers share their routing tables with neighbours\nLink state: every router learns the full topology and runs Dijkstra"),
        ("Application Layer: HTTP and DNS", 2, 60, "DNS: translates domain names into IP addresses\nHTTP: the request-response protocol of the web"),
    ]),
}

# topic name -> [(question, correct, [3 wrong], explanation)]
QUIZZES = {
    "Stacks and Queues": [
        ("Which principle does a stack follow?", "Last in, first out (LIFO)", ["First in, first out (FIFO)", "Random access", "Priority order"], "A stack removes the most recently added element first."),
        ("Which operation adds an element to a queue?", "Enqueue", ["Pop", "Push", "Peek"], "Enqueue inserts at the rear of a queue."),
        ("Which data structure is typically used to implement function call management?", "Stack", ["Queue", "Heap", "Graph"], "The call stack stores return addresses and local variables."),
        ("Which structure would you use for a print job spooler?", "Queue", ["Stack", "Binary tree", "Hash set"], "Jobs are printed in the order they arrive (FIFO)."),
    ],
    "Trees and Binary Search Trees": [
        ("In a BST, where are smaller keys stored relative to a node?", "In the left subtree", ["In the right subtree", "At the root only", "In the parent"], "BST ordering puts smaller keys on the left."),
        ("Which traversal of a BST visits keys in sorted order?", "In-order", ["Pre-order", "Post-order", "Level-order"], "In-order visits left, node, right."),
        ("What is the maximum number of children of a binary tree node?", "2", ["1", "3", "Unlimited"], "'Binary' means at most two children."),
        ("What is the worst-case search time in an unbalanced BST with n nodes?", "O(n)", ["O(log n)", "O(1)", "O(n log n)"], "A skewed tree degenerates into a linked list."),
    ],
    "Sorting Algorithms": [
        ("What is the time complexity of merge sort?", "O(n log n)", ["O(n^2)", "O(n)", "O(log n)"], "Merge sort halves the input and merges in linear time."),
        ("Which sorting algorithm is NOT comparison based?", "Counting sort", ["Merge sort", "Quick sort", "Heap sort"], "Counting sort uses key counts, not comparisons."),
        ("Which algorithm repeatedly swaps adjacent out-of-order elements?", "Bubble sort", ["Merge sort", "Selection sort", "Shell sort"], "That is exactly bubble sort."),
    ],
    "SQL Queries and Joins": [
        ("Which join returns only rows with matching values in both tables?", "INNER JOIN", ["LEFT JOIN", "FULL OUTER JOIN", "CROSS JOIN"], "INNER JOIN keeps matches only."),
        ("Which clause filters groups after aggregation?", "HAVING", ["WHERE", "ORDER BY", "LIMIT"], "WHERE filters rows before grouping; HAVING filters groups."),
        ("Which SQL keyword removes duplicate rows from a result?", "DISTINCT", ["UNIQUE", "GROUP", "ONLY"], "SELECT DISTINCT returns unique rows."),
        ("What does COUNT(*) return?", "The number of rows", ["The sum of all columns", "The number of columns", "The largest value"], "COUNT(*) counts rows."),
    ],
    "Normalisation": [
        ("What does First Normal Form (1NF) require?", "Atomic column values", ["No transitive dependencies", "No partial dependencies", "Only one table"], "1NF forbids repeating groups and multi-valued columns."),
        ("What is the main goal of normalisation?", "Reduce redundancy and anomalies", ["Increase storage use", "Speed up every query", "Remove all keys"], "Normalisation avoids update, insert and delete anomalies."),
        ("3NF removes which kind of dependency?", "Transitive dependency", ["Partial dependency only", "Foreign keys", "Composite keys"], "In 3NF no non-key attribute depends on another non-key attribute."),
    ],
    "Deadlocks": [
        ("Which is NOT a necessary condition for deadlock?", "Preemption", ["Mutual exclusion", "Hold and wait", "Circular wait"], "Deadlock requires NO preemption; allowing preemption breaks it."),
        ("What does the Banker's algorithm do?", "Avoids unsafe resource allocation", ["Schedules the CPU", "Manages page tables", "Encrypts data"], "It grants requests only if the system stays in a safe state."),
        ("A cycle in a resource-allocation graph with single instances indicates:", "A deadlock", ["A safe state", "Starvation only", "A page fault"], "With one instance per resource, a cycle means deadlock."),
    ],
    "CPU Scheduling": [
        ("Which scheduling algorithm gives each process a fixed time slice?", "Round robin", ["SJF", "FCFS", "Priority"], "Round robin rotates processes by time quantum."),
        ("Which algorithm minimises average waiting time (when burst times are known)?", "Shortest job first", ["Round robin", "FCFS", "Multilevel queue"], "SJF is provably optimal for average waiting time."),
        ("What problem can priority scheduling cause?", "Starvation", ["Thrashing", "Fragmentation", "Deadlock only"], "Low priority processes may never run without aging."),
    ],
    "IP Addressing and Subnetting": [
        ("How many bits are in an IPv4 address?", "32", ["16", "64", "128"], "IPv4 uses 32 bits (four octets)."),
        ("How many usable hosts are in a /24 network?", "254", ["256", "255", "512"], "256 addresses minus network and broadcast = 254."),
        ("Which subnet mask corresponds to /24?", "255.255.255.0", ["255.255.0.0", "255.0.0.0", "255.255.255.192"], "/24 means 24 network bits = 255.255.255.0."),
        ("Which address class has the default mask 255.255.0.0?", "Class B", ["Class A", "Class C", "Class D"], "Class B uses a /16 default mask."),
    ],
    "Transport Layer: TCP and UDP": [
        ("Which protocol provides reliable ordered delivery?", "TCP", ["UDP", "IP", "ICMP"], "TCP uses acknowledgements and retransmission."),
        ("Which protocol is better for live video calls where speed matters more than perfect delivery?", "UDP", ["TCP", "FTP", "SMTP"], "UDP has lower overhead and no retransmission delay."),
        ("How many steps are in the TCP connection setup?", "3 (three-way handshake)", ["2", "4", "1"], "SYN, SYN-ACK, ACK."),
    ],
}

TEMPLATES = {
    "Python Programming": ("#7c3aed", [("Variables and data types", 1, 45, "Variable: a name bound to a value\nList: an ordered, mutable collection"), ("Functions and modules", 2, 60, "Function: a reusable block of code\nModule: a file of Python definitions"), ("Object-oriented programming", 3, 90, "Class: a blueprint for objects\nInheritance: a class reuses behaviour of a parent class"), ("File handling and exceptions", 3, 60, "")]),
    "Discrete Mathematics": ("#db2777", [("Sets and relations", 2, 60, ""), ("Propositional logic", 3, 75, "Tautology: a statement that is always true\nContradiction: a statement that is always false"), ("Graph theory basics", 4, 90, ""), ("Counting and probability", 4, 90, "")]),
}


class Command(BaseCommand):
    help = "Seed development demo data (idempotent). Prints the demo logins. Development only."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete the demo student's data first and rebuild it.")
        parser.add_argument("--allow-production", action="store_true", help="Run even though DJANGO_DEBUG is false (not recommended).")

    @transaction.atomic
    def handle(self, *args, **opts):
        if not settings.DEBUG and not opts["allow_production"]:
            raise CommandError("seed_demo creates well-known demo passwords and is for development only (DJANGO_DEBUG=False).")
        User = get_user_model()

        admin, _ = User.objects.get_or_create(email=DEMO_ADMIN["email"], defaults={
            "username": DEMO_ADMIN["email"], "first_name": DEMO_ADMIN["first_name"], "last_name": DEMO_ADMIN["last_name"], "role": "admin", "is_superuser": True})
        admin.role, admin.is_superuser = "admin", True
        admin.set_password(DEMO_ADMIN["password"])
        admin.save()

        if opts["reset"]:
            User.objects.filter(email=DEMO_STUDENT["email"]).delete()
        student, created = User.objects.get_or_create(email=DEMO_STUDENT["email"], defaults={
            "username": DEMO_STUDENT["email"], "first_name": DEMO_STUDENT["first_name"], "last_name": DEMO_STUDENT["last_name"], "role": "student",
            "timezone": "Asia/Kolkata"})
        student.set_password(DEMO_STUDENT["password"])
        student.role = "student"
        student.save()
        today = local_today(student)

        for weekday in range(7):
            Availability.objects.get_or_create(user=student, weekday=weekday, defaults={"minutes": 120 if weekday < 5 else 180})

        new_topics = 0
        for name, (color, offset, topics) in SYLLABUS.items():
            subject, _ = Subject.objects.get_or_create(user=student, name=name, defaults={"color": color})
            Exam.objects.get_or_create(subject=subject, defaults={"date": today + timedelta(days=offset), "notes": "Demo exam"})
            for pos, (tname, difficulty, minutes, notes) in enumerate(topics):
                _, made = Topic.objects.get_or_create(subject=subject, name=tname, defaults={
                    "difficulty": difficulty, "estimated_minutes": minutes, "notes": notes, "position": pos})
                new_topics += made

        quiz_count = 0
        for topic_name, questions in QUIZZES.items():
            quiz, made = Quiz.objects.get_or_create(owner=None, topic_key=topic_name.lower(), title=f"{topic_name}: core concepts",
                                                    defaults={"source": "bank", "created_by": admin})
            quiz_count += made
            for pos, (text, correct, wrong, why) in enumerate(questions):
                choices = [correct] + wrong
                # deterministic, non-obvious position of the right answer
                shift = (len(text) + pos) % 4
                choices = choices[-shift:] + choices[:-shift] if shift else choices
                Question.objects.get_or_create(quiz=quiz, text=text, defaults={
                    "choices": choices, "correct_index": choices.index(correct), "explanation": why, "position": pos})

        for tname, (color, topics) in TEMPLATES.items():
            tpl, _ = SubjectTemplate.objects.get_or_create(name=tname, defaults={"color": color, "created_by": admin, "description": "Starter syllabus template"})
            for pos, (n, d, m, notes) in enumerate(topics):
                TemplateTopic.objects.get_or_create(template=tpl, name=n, defaults={"difficulty": d, "estimated_minutes": m, "notes": notes, "position": pos})

        if not PlanSummary.objects.filter(user=student).exists():
            plan = planning.generate_plan(student, today=today)
            self.stdout.write(f"Generated initial plan: {plan['total_scheduled_minutes']} study minutes scheduled, shortfall={plan['has_shortfall']}.")

        self.stdout.write(self.style.SUCCESS("Demo data ready (safe to re-run)."))
        self.stdout.write(f"  Student  {DEMO_STUDENT['email']}  /  {DEMO_STUDENT['password']}")
        self.stdout.write(f"  Admin    {DEMO_ADMIN['email']}  /  {DEMO_ADMIN['password']}   (also valid for /admin/)")
        self.stdout.write("  These credentials are for local development only.")
