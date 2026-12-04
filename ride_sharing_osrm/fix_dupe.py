if __name__ == "__main__":
    with open('bot.py', 'r', encoding='utf-8') as f:
        text = f.read()

    import re
    pattern = r'    except Exception as e:\n        print\(\"SOS Error:\", e\)'

    matches = list(re.finditer(pattern, text))
    if len(matches) > 1:
        last_match = matches[-1]
        text = text[:last_match.start()] + text[last_match.end():]
        with open('bot.py', 'w', encoding='utf-8') as f:
            f.write(text)
        print('Deleted duplicate except block')
    else:
        print('Not enough matches')
