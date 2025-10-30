import re
import socket
import threading
import sys
import os

client_active = True
check_user_event = threading.Event() 
check_user_result = False
check_lock = threading.Lock()

def listen_to_server(client_socket, my_username):
    """Escucha los mensajes del servidor en un hilo separado."""
    global client_active, check_user_result

    while client_active:
        try:
            message = client_socket.recv(1024).decode('utf-8')
            if not message:
                print("\n[Conexión cerrada por el servidor]")
                client_active = False
                break
            
            # --- Lógica de verificación ---
            if message.startswith("USER_OK:"):
                with check_lock:
                    check_user_result = True
                check_user_event.set() # Avisa al hilo principal
                continue # No imprime este mensaje
            
            elif message.startswith("USER_FAIL:"):
                with check_lock:
                    check_user_result = False
                check_user_event.set() # Avisa al hilo principal
                continue # No imprime este mensaje
            # --- Fin lógica ---

            elif message.startswith("USER_LIST:"):
                users = message.split(':', 1)[1].split(',')
                print("\n[Usuarios Conectados]:")
                for u in users:
                    if u == my_username:
                        print(f"  * {u} (Tú)")
                    else:
                        print(f"  * {u}")
                print("Escribe un comando ('usuario', 'chatear <nombre>', 'salir'): ", end="")
            
            elif message.startswith("FROM:"):
                _, sender, content = message.split(':', 2)
                print(f"\n[Mensaje de {sender}]: {content}")
                print("Escribe tu mensaje (o 'chao' para salir): ", end="")

            elif message.startswith("ANNOUNCE:"):
                print(f"\n[Servidor]: {message.split(':', 1)[1]}")
                print("Escribe un comando ('usuario', 'chatear <nombre>', 'salir'): ", end="")

            elif message.startswith("ERROR:"):
                # Este error es para "Nombre de usuario ya existe"
                print(f"\n[Error del Servidor]: {message.split(':', 1)[1]}")
                print("Escribe un comando ('usuario', 'chatear <nombre>', 'salir'): ", end="")
            
            elif message.startswith("OK:"):
                 print(f"\n[Servidor]: {message.split(':', 1)[1]}")

            else:
                print(f"\n[Info]: {message}")
            
            sys.stdout.flush()

        except ConnectionAbortedError:
            if client_active:
                print("\n[Te has desconectado del servidor]")
            client_active = False
            break
        except Exception as e:
            if client_active:
                print(f"\n[Error de red]: {e}")
            client_active = False
            break
    
    if not client_active:
        print("Presiona Enter para salir.")
        os._exit(1)


def start_client():
    """Inicia el cliente y el bucle principal de entrada."""
    global client_active, check_user_result
    
    host = input("Introduce la URL (host/IP) del servidor: ")
    try:
        port = int(input("Introduce el puerto: "))
    except ValueError:
        print("Puerto inválido.")
        return
    
    client_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        client_socket.connect((host, port))
    except Exception as e:
        print(f"No se pudo conectar al servidor en {host}:{port}. Error: {e}")
        return

    # Bucle de registro de nombre de usuario (MANTIENE LA CONEXIÓN)
    username = ""
    while True: 
        username_input = input("Introduce tu nombre de usuario: ")
        if not username_input:
            print("El nombre de usuario no puede estar vacío.")
            continue

        try:
            client_socket.send(username_input.encode('utf-8'))
            response = client_socket.recv(1024).decode('utf-8')
            
            if response.startswith("OK:"):
                print(f"[Servidor] {response.split(':', 1)[1]}")
                username = username_input
                break # Éxito, salimos del bucle
                
            elif response.startswith("ERROR:"):
                # Error (ej. "ya en uso"), imprimimos y el bucle continúa
                print(f"[Error] {response.split(':', 1)[1]}")
                print("Por favor, intenta con un nombre de usuario diferente.")
            
            else:
                print(f"[Servidor] Respuesta inesperada: {response}")

        except Exception as e:
            print(f"Error durante el registro: {e}")
            client_socket.close()
            return

    # Iniciar el hilo de escucha
    listener_thread = threading.Thread(target=listen_to_server, args=(client_socket, username), daemon=True)
    listener_thread.start()

    # Bucle principal de entrada del usuario
    chatting_with = None 

    while client_active:
        try:
            if chatting_with is None:
                # --- MODO TERMINAL ---
                prompt = "Escribe un comando ('usuario', 'chatear <nombre>', 'salir'): "
                command_raw = input(prompt)
                command = command_raw.lower()

                if not client_active: break
                # # expresiones regular  para los comandos  usuario, usuarios Usuario, Usuarios, USUARIO, USUARIOS
                # if  command in ["usuario", "usuarios", "Usuario", "Usuarios", "USUARIO", "USUARIOS"]:
                if re.match(r"^usuarios?$", command, re.IGNORECASE):
                    client_socket.send("LIST_USERS".encode('utf-8'))
                
                # --- LÓGICA DE VERIFICACIÓN ---
                # elif command.startswith("chatear "):
                elif re.match(r"^chatear\s+.+", command, re.IGNORECASE):
                    target_user = command_raw.split(" ", 1)[1] 
                    
                    if target_user == username: 
                        print("No puedes chatear contigo mismo.")
                    else:
                        # 1. Limpia el evento y envía la petición
                        check_user_event.clear()
                        client_socket.send(f"CHECK_USER:{target_user}".encode('utf-8'))
                        
                        # 2. Espera la respuesta del hilo de escucha
                        print(f"Verificando usuario '{target_user}'...")
                        if not check_user_event.wait(timeout=5.0): # Espera 5 seg
                            print("[Error] El servidor no respondió a la verificación.")
                            continue
                        
                        # 3. Lee el resultado que puso el hilo de escucha
                        with check_lock:
                            user_exists = check_user_result
                        
                        # 4. Decide si entra al chat
                        if user_exists:
                            chatting_with = target_user
                            print(f"--- Has iniciado un chat con {target_user}. Escribe 'chao' para salir. ---")
                        else:
                            print(f"[Error] El usuario '{target_user}' no está conectado o no existe.")
                # --- FIN LÓGICA VERIFICACIÓN ---

                # elif command == "salir":
                elif re.match(r"^salir$", command, re.IGNORECASE):
                    print("Desconectando...")
                    client_active = False
                    client_socket.close()
                    break
                
                # elif command == "chao":
                elif re.match(r"^chao$", command, re.IGNORECASE):
                    print("No estás en un chat. Escribe 'chatear <nombre>' para iniciar uno.")

                else:
                    if command.strip():
                        print("Comando no válido.")
            
            else:
                # --- MODO CHAT ---
                prompt = f"Escribe tu mensaje para {chatting_with} (o 'chao' para salir): "
                message_raw = input(prompt)
                message_lower = message_raw.lower()

                if not client_active: break

                if message_lower == "chao":
                    print(f"--- Has cerrado el chat con {chatting_with}. Volviendo a la terminal. ---")
                    chatting_with = None
                
                else:
                    client_socket.send(f"MSG:{chatting_with}:{message_raw}".encode('utf-8'))

        except KeyboardInterrupt:
            print("\nDesconectando (Ctrl+C)...")
            client_active = False
            client_socket.close()
            break
        except Exception as e:
            if client_active:
                print(f"Error al enviar mensaje: {e}")
                client_active = False
                client_socket.close()
            break

if __name__ == "__main__":
    start_client()