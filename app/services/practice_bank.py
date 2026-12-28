"""Local interview practice questions. Keep IDs stable across releases."""

# Each entry holds keywords, prompt, answer, distractors and a teaching note.
# Empty keywords indicate a question suitable for any role.
BANK: dict[str, tuple[tuple[str, ...], str, str, tuple[str, str, str], str]] = {
    # Communication, reasoning and project work
    "brief_speed_1": (
        (),
        "A client asks for a 'faster' weekly report. Which follow-up establishes a measurable goal?",
        "Which step feels slow, how long does it take now, and what time would be acceptable?",
        (
            "Would you like us to send the report on a different weekday?",
            "Which reporting tool would you prefer the team to use?",
            "Should the team remove the charts from the report?",
        ),
        "Identify the bottleneck, baseline and target before picking a solution.",
    ),
    "star_action_1": (
        (),
        "In a STAR interview answer, which sentence describes your personal action?",
        "I mapped the handoffs and created a checklist for the two teams.",
        (
            "Our team had missed three delivery dates in a row.",
            "My responsibility was to reduce delays before the next release.",
            "On-time deliveries rose from 70% to 90% the following month.",
        ),
        "STAR stands for situation, task, action and result. The action explains what you actually did.",
    ),
    "parallel_work_1": (
        (),
        "Two teammates start together. One needs 3 hours to prepare figures and the other needs 5 hours "
        "to draft text. A 2-hour review requires both pieces. What is the earliest finish?",
        "7 hours after starting",
        ("5 hours after starting", "8 hours after starting", "10 hours after starting"),
        "The first two tasks overlap. The review starts after the longer task finishes, so allow 5 + 2 hours.",
    ),
    "rate_change_1": (
        (),
        "An onboarding completion rate rose from 40% to 50%. What is the relative increase?",
        "25%",
        ("10%", "20%", "50%"),
        "The gain is 10 percentage points. Divide that gain by the original 40% to get a 25% relative increase.",
    ),
    "weighted_rate_1": (
        (),
        "A morning team resolves 18 of 20 requests and an evening team resolves 42 of 60. "
        "What fraction of all requests did they resolve?",
        "75%",
        ("70%", "80%", "90%"),
        "They resolved 60 of 80 requests. Averaging the two team percentages would give unequal groups equal weight.",
    ),
    "project_update_1": (
        (),
        "A supplier delay puts a Friday delivery at risk. Which update gives a manager a clear decision "
        "to make and a deadline for making it?",
        "Friday is at risk. Please approve the backup supplier by noon today to keep the date.",
        (
            "The supplier is late. We will have more information by noon today.",
            "Friday is at risk. Could you review the backup supplier when convenient?",
            "The team will meet at noon to discuss whether Friday is still possible.",
        ),
        "A useful escalation states the impact, the decision needed and when that decision is due.",
    ),
    "evidence_cause_1": (
        (),
        "Sales rose in the same week that a store extended its hours and launched a discount. "
        "With only these observations, which conclusion is justified?",
        "Sales rose, but the separate effect of each change is unknown.",
        (
            "The discount accounted for the entire increase.",
            "The longer opening hours accounted for the entire increase.",
            "The two changes contributed equally to the increase.",
        ),
        "Both changes happened together. A comparison that isolates one change would help estimate its effect.",
    ),
    "sample_bias_1": (
        (),
        "A team wants feedback from everyone who tried a course, including people who left early. "
        "Which sampling method gives each participant an equal chance of being invited?",
        "Draw a simple random sample from everyone who started the course.",
        (
            "Invite every fifth person who earned a completion certificate.",
            "Ask for volunteers at the final class.",
            "Invite the same number of people from each score band among graduates.",
        ),
        "The sampling list needs to include people who left early. A random draw from all starters includes that group.",
    ),
    "reproduce_issue_1": (
        (),
        "A teammate cannot reproduce a problem you saw when exporting a report. "
        "What information best helps them repeat it?",
        "The exact steps, sample inputs, app version, and expected and actual outputs",
        (
            "The customer impact, priority and proposed date for a fix",
            "The names of affected teams and how often they export reports",
            "The planned release date, feature owner and original project goals",
        ),
        "Specific inputs and steps let another person repeat the same operation and compare outcomes.",
    ),
    "scope_test_1": (
        (),
        "A requirement says orders of 500 or more qualify for free delivery. "
        "Order totals are whole numbers. Which pair tests the two values immediately across the cutoff?",
        "499 and 500",
        ("498 and 499", "500 and 501", "499 and 501"),
        "499 is the largest ineligible total. The phrase 'or more' makes 500 the smallest eligible total.",
    ),
    # Programming
    "python_list_1": (
        ("python", "python developer", "backend"),
        "In Python, you run a = [1, 2], then b = a, then b.append(3). What is a now?",
        "[1, 2, 3]",
        ("[1, 2]", "[3]", "None"),
        "Assignment gives both names the same list. To make an independent shallow copy, use b = a.copy().",
    ),
    "python_dict_1": (
        ("python", "python developer", "data analyst"),
        "In Python, counts = {'red': 2}. What does counts.get('blue', 0) return, and what happens to counts?",
        "It returns 0 and leaves counts unchanged.",
        (
            "It returns 0 and inserts 'blue' into counts.",
            "It returns None and leaves counts unchanged.",
            "It raises KeyError because 'blue' is missing.",
        ),
        "dict.get returns the supplied default for a missing key. Use setdefault if you also want to insert it.",
    ),
    "python_slice_1": (
        ("python", "python developer", "data science"),
        "What does the Python expression [10, 20, 30, 40, 50, 60][1:5:2] produce?",
        "[20, 40]",
        ("[10, 30, 50]", "[20, 40, 60]", "[20, 30, 40, 50]"),
        "The slice starts at index 1, advances by 2 and stops before index 5. It takes indices 1 and 3.",
    ),
    "java_string_1": (
        ("java", "java developer", "spring boot"),
        "Two non-null Java String objects may have different identities. "
        "Which expression checks whether they contain exactly the same characters, including case?",
        "a.equals(b)",
        ("a == b", "a.equalsIgnoreCase(b)", "a.length() == b.length()"),
        "String.equals compares character content. The == operator checks whether the references point to the same object.",
    ),
    "java_override_1": (
        ("java", "java developer", "oop", "object oriented programming"),
        "Dog extends Animal and overrides its public instance method sound(). "
        "After Animal pet = new Dog(), which implementation runs when you call pet.sound()?",
        "Dog's sound() implementation",
        (
            "Animal's sound() implementation",
            "Both implementations automatically, starting with Animal's",
            "Neither, because the assignment fails to compile",
        ),
        "Java selects the overridden instance method using the object's runtime class. The reference type is Animal here.",
    ),
    "js_array_1": (
        ("javascript", "typescript", "js", "react", "frontend"),
        "What does [1, 2, 3, 4].filter(x => x % 2 === 0).map(x => x * 3) return in JavaScript?",
        "[6, 12]",
        ("[2, 4]", "[3, 9]", "[3, 6, 9, 12]"),
        "filter keeps 2 and 4. map then triples each of those values and returns a new array.",
    ),
    "js_equality_1": (
        ("javascript", "typescript", "js", "frontend", "node.js"),
        "A JavaScript form field gives you the string '0'. What is the value of '0' === 0?",
        "false",
        ("true", "undefined", "A TypeError is thrown"),
        "Strict equality compares types as well as values. The string and the number have different types.",
    ),
    "js_promise_1": (
        ("javascript", "js", "typescript", "node.js", "react"),
        "A browser runs these statements in one script. In what order are the letters logged? "
        "console.log('A'); Promise.resolve().then(() => console.log('B')); console.log('C');",
        "A, C, B",
        ("A, B, C", "B, A, C", "A, C only"),
        "The promise callback waits in the microtask queue until the current synchronous code has finished.",
    ),
    # Web foundations
    "html_label_1": (
        ("html", "html5", "web development", "frontend", "accessibility"),
        "In plain HTML, a label and a text input are siblings. "
        "Which input attribute should match the label's for attribute so clicking the label focuses the input?",
        "id",
        ("name", "value", "placeholder"),
        "A label's for value references the control's unique id. The name attribute identifies submitted form data.",
    ),
    "css_box_1": (
        ("css", "css3", "frontend", "web development", "ui developer"),
        "A CSS block has width: 200px, padding: 10px on each side, a 2px border on each side and "
        "box-sizing: border-box. How wide is its content area with no scrollbar?",
        "176px",
        ("200px", "180px", "224px"),
        "The 200px includes padding and borders. Subtract 2 × (10px + 2px) to get 176px.",
    ),
    "web_resize_1": (
        ("css", "frontend", "responsive design", "web design", "web development"),
        "Which CSS media query applies a layout only when the viewport is at least 768px wide?",
        "@media (min-width: 768px)",
        ("@media (max-width: 768px)", "@media (width: 768px)", "@media (min-height: 768px)"),
        "min-width includes the threshold and all wider viewports. An exact width test matches only that width.",
    ),
    # SQL
    "sql_count_1": (
        ("sql", "mysql", "postgresql", "sqlite", "data analyst", "database"),
        "A table has four rows. The score values are 8, NULL, 8 and 10. "
        "What does SELECT COUNT(*), COUNT(score) FROM results return?",
        "4, 3",
        ("4, 2", "3, 3", "4, 4"),
        "COUNT(*) counts rows. COUNT(score) skips NULLs and counts both occurrences of 8.",
    ),
    "sql_join_1": (
        ("sql", "mysql", "postgresql", "sqlite", "database", "data engineer"),
        "Your query starts FROM customers c. You need every customer, matching orders when available, "
        "and no orders without a matching customer. Which join on c.id = o.customer_id fits?",
        "LEFT JOIN orders o",
        ("INNER JOIN orders o", "RIGHT JOIN orders o", "FULL OUTER JOIN orders o"),
        "A left join preserves all rows from customers and fills the order columns with NULLs for unmatched customers.",
    ),
    "sql_group_1": (
        ("sql", "mysql", "postgresql", "sqlite", "database", "data analyst"),
        "After GROUP BY department, which SQL clause keeps only departments with at least five rows?",
        "HAVING COUNT(*) >= 5",
        ("WHERE COUNT(*) >= 5", "HAVING COUNT(*) > 5", "ORDER BY COUNT(*) DESC"),
        "HAVING filters aggregated groups. The inclusive comparison keeps groups of exactly five as well.",
    ),
    # Data science and machine learning
    "ml_precision_1": (
        ("machine learning", "ml", "data science", "data scientist", "classification"),
        "A model flagged 20 photos as containing a cat. Of those, 15 really contained a cat. "
        "It missed 10 other cat photos. What is its precision for the cat class?",
        "75%",
        ("60%", "50%", "25%"),
        "Precision is correct positive predictions divided by all positive predictions, or 15/20. The missed cats affect recall.",
    ),
    "ml_split_1": (
        ("machine learning", "ml", "data science", "data scientist", "scikit-learn"),
        "You will standardize features using their means and standard deviations. "
        "Which approach keeps the held-out test data out of training and uses consistent scales?",
        "Fit the scaler on training data and use that fitted scaler for both sets.",
        (
            "Fit the scaler on the full dataset before splitting it.",
            "Fit separate scalers on the training set and test set.",
            "Fit the scaler on test data and use it for both sets.",
        ),
        "Learn preprocessing parameters from training examples alone. Applying the same transformation keeps both sets comparable.",
    ),
    "stats_median_1": (
        ("statistics", "data science", "data analysis", "data analyst", "analytics"),
        "Delivery times in minutes are 12, 13, 15, 16 and 94. What is the median delivery time?",
        "15 minutes",
        ("30 minutes", "14 minutes", "16 minutes"),
        "The median is the middle value after sorting. The long delay raises the mean to 30 minutes.",
    ),
    "ml_overfit_1": (
        ("machine learning", "ml", "deep learning", "data science", "data scientist"),
        "Across several epochs, training loss keeps falling while validation loss steadily rises. "
        "The datasets and evaluation method are unchanged. What does this pattern most strongly suggest?",
        "The model is overfitting the training examples.",
        (
            "The model is generalizing better with each epoch.",
            "The training loss has stopped improving.",
            "The validation set is identical to the training set.",
        ),
        "A widening loss gap suggests poorer performance on unseen examples. Compare checkpoints using validation loss.",
    ),
    # Computer science and version control
    "queue_order_1": (
        ("data structures", "dsa", "computer science", "software engineer", "software developer"),
        "An empty FIFO queue receives A, B and C in that order. One item is removed, then D is added. "
        "Which item will be removed next?",
        "B",
        ("A", "C", "D"),
        "First in, first out means A leaves first. After D joins, the queue from front to back is B, C, D.",
    ),
    "binary_search_1": (
        ("algorithms", "dsa", "computer science", "software engineer", "software developer"),
        "A standard binary search checks the middle element of a sorted array, then discards half the "
        "remaining range. How does the worst-case number of checks grow with the array length n?",
        "Logarithmically, O(log n)",
        ("Linearly, O(n)", "Quadratically, O(n²)", "It stays constant, O(1)"),
        "Repeated halving gives logarithmic growth. Doubling the input size adds roughly one more check.",
    ),
    "git_staged_1": (
        ("git", "github", "version control", "software developer", "software engineer"),
        "You staged a file in Git and then edited it again. Which command shows only the changes "
        "staged for your next commit compared with HEAD?",
        "git diff --staged",
        ("git diff", "git diff HEAD", "git log -1 -p"),
        "The staged comparison shows the index against HEAD. Plain git diff shows the later unstaged edits.",
    ),
    # Electronics and spreadsheets
    "circuit_series_1": (
        ("electronics", "electrical", "electrical engineering", "embedded systems", "iot"),
        "An ideal 6 V source is connected across two 1 kΩ resistors in series. "
        "What current flows through each resistor?",
        "3 mA",
        ("6 mA", "12 mA", "1.5 mA"),
        "Series resistances add to 2 kΩ. Ohm's law gives 6 V / 2,000 Ω = 0.003 A, or 3 mA, throughout the loop.",
    ),
    "logic_xor_1": (
        ("electronics", "digital electronics", "embedded systems", "electrical", "digital logic"),
        "A digital circuit has two inputs. Its output is 1 only when exactly one input is 1. "
        "Which single gate implements this behavior?",
        "XOR",
        ("OR", "AND", "NOR"),
        "XOR is high for 01 and 10. An ordinary OR gate is also high for 11.",
    ),
    "excel_reference_1": (
        ("excel", "microsoft excel", "spreadsheets", "finance", "accounting"),
        "In Excel, each price in column B must be multiplied by the same rate in F1. "
        "Which formula in C2 keeps F1 fixed and moves to the next price when filled down?",
        "=B2*$F$1",
        ("=$B$2*F1", "=B2*$F1", "=$B$2*$F$1"),
        "The dollar signs fix the rate's column and row. The relative reference B2 becomes B3 in the next row.",
    ),
    "excel_sumif_1": (
        ("excel", "microsoft excel", "spreadsheets", "operations", "finance", "sales"),
        "An Excel worksheet lists regions in A2:A50 and sales amounts in B2:B50. "
        "Which formula adds only the sales for the East region?",
        '=SUMIF(A2:A50,"East",B2:B50)',
        (
            '=COUNTIF(A2:A50,"East")',
            '=SUMIF(B2:B50,"East",A2:A50)',
            '=AVERAGEIF(A2:A50,"East",B2:B50)',
        ),
        "SUMIF checks the region range against the criterion and adds the amounts from matching rows.",
    ),
    "excel_average_1": (
        ("excel", "microsoft excel", "spreadsheets", "accounting", "data entry"),
        "In Excel, A1 contains 10, A2 is empty, A3 contains 0 and A4 contains 20. "
        "What does =AVERAGE(A1:A4) return?",
        "10",
        ("7.5", "15", "30"),
        "AVERAGE skips empty cells but counts a numeric zero. The three numbers total 30, giving 30 / 3 = 10.",
    ),
}
