if __name__ == "__main__":
    import re

    with open('main.py', 'r', encoding='utf-8') as f:
        text = f.read()

    # Make sure BackgroundTasks is imported
    if 'BackgroundTasks' not in text or 'from fastapi import' in text and 'BackgroundTasks' not in text.split('from fastapi import')[1].split('\n')[0]:
        text = text.replace('from fastapi import FastAPI, Depends, HTTPException, WebSocket, WebSocketDisconnect, Request', 
                            'from fastapi import FastAPI, Depends, HTTPException, WebSocket, WebSocketDisconnect, Request, BackgroundTasks')
        # Or just add it at the top
        text = 'from fastapi import BackgroundTasks\n' + text

    with open('main.py', 'w', encoding='utf-8') as f:
        f.write(text)
    print("main.py fixed")
