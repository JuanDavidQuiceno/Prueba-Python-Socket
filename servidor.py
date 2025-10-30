import socket
import threading

# Diccionario para almacenar los clientes conectados (nombre_usuario -> socket)
clients = {}
# Lock para proteger el acceso al diccionario de clientes (necesario por los hilos)
clients_lock = threading.Lock()

def broadcast(message, originator_socket):
    """Envía un mensaje a todos los clientes, excepto al que lo originó."""
    with clients_lock:
        for client_socket in clients.values():
            if client_socket != originator_socket:
                try:
                    client_socket.send(message)
                except:
                    # Si hay un error (ej. socket cerrado), lo ignoramos por ahora
                    pass

def handle_client(client_socket):
    """Maneja la conexión de un cliente individual en un hilo separado."""
    
    # Bucle de registro de usuario
    username = None
    try:
        while True: 
            username_attempt = client_socket.recv(1024).decode('utf-8')
            if not username_attempt:
                client_socket.close()
                return

            with clients_lock:
                if username_attempt in clients:
                    client_socket.send("ERROR:El nombre de usuario ya está en uso.".encode('utf-8'))
                    continue 
                else:
                    username = username_attempt
                    clients[username] = client_socket
                    client_socket.send("OK:Conectado al servidor.".encode('utf-8'))
                    print(f"[Servidor] {username} se ha conectado.")
                    break
    
    except Exception as e:
        print(f"[Error de registro] {e}")
        client_socket.close()
        return

    if username is None:
        client_socket.close()
        return

    # Avisar a los demás
    broadcast(f"ANNOUNCE:{username} se ha unido al chat.".encode('utf-8'), client_socket)

    # Bucle principal de mensajes
    try:
        while True:
            message = client_socket.recv(1024).decode('utf-8')
            if not message:
                break 

            if message == "LIST_USERS":
                with clients_lock:
                    user_list = ",".join(clients.keys())
                client_socket.send(f"USER_LIST:{user_list}".encode('utf-8'))
            
            # --- INICIO DEL NUEVO BLOQUE ---
            elif message.startswith("CHECK_USER:"):
                target_user = message.split(':', 1)[1]
                
                with clients_lock:
                    # Comprobación sensible a mayúsculas
                    target_socket = clients.get(target_user) 
                
                if target_socket:
                    # El usuario existe
                    client_socket.send(f"USER_OK:{target_user}".encode('utf-8'))
                else:
                    # El usuario NO existe
                    client_socket.send(f"USER_FAIL:{target_user}".encode('utf-8'))
            # --- FIN DEL NUEVO BLOQUE ---

            elif message.startswith("MSG:"):
                parts = message.split(':', 2)
                if len(parts) == 3:
                    _, target_user, content = parts
                    
                    with clients_lock:
                        target_socket = clients.get(target_user)
                    
                    if target_socket:
                        try:
                            target_socket.send(f"FROM:{username}:{content}".encode('utf-8'))
                        except:
                            client_socket.send(f"ERROR:No se pudo enviar el mensaje a {target_user}.".encode('utf-8'))
                    else:
                        # Este error ahora solo saltará si el usuario se desconecta
                        # justo cuando se envía el mensaje.
                        client_socket.send(f"ERROR:Usuario '{target_user}' no encontrado o desconectado.".encode('utf-8'))

    except Exception as e:
        print(f"[Error] {e}")

    # Limpieza al desconectar
    with clients_lock:
        if username in clients:
            del clients[username]
    
    client_socket.close()
    print(f"[Servidor] {username} se ha desconectado.")
    broadcast(f"ANNOUNCE:{username} ha abandonado el chat.".encode('utf-8'), client_socket)


def start_server():
    """Inicia el servidor principal."""
    host = '127.0.0.1'  # Escuchar en todas las interfaces
    port = 8000       # Puedes cambiar este puerto

    server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_socket.bind((host, port))
    server_socket.listen(10) # Aceptar hasta 10 conexiones en cola

    print(f"[*] Servidor escuchando en {host}:{port}")

    while True:
        # Aceptar una nueva conexión
        client_socket, addr = server_socket.accept()
        print(f"[*] Nueva conexión aceptada de {addr[0]}:{addr[1]}")
        
        # Iniciar un nuevo hilo para manejar al cliente
        client_handler = threading.Thread(target=handle_client, args=(client_socket,))
        client_handler.start()

if __name__ == "__main__":
    start_server()