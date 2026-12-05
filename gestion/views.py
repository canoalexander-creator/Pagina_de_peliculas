from functools import wraps
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, logout
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.models import User
from django.contrib import messages
from django.core.paginator import Paginator
from django.db import IntegrityError
from django.db.models import Count, Avg, Q
from .models import Pelicula, Categoria, Resena
from .forms import PeliculaForm, CategoriaForm, ResenaForm




def es_admin(user):
    return user.is_authenticated and (user.is_staff or user.is_superuser)




def solo_admin(view_func):
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not request.user.is_authenticated:
            messages.warning(request, 'Debes iniciar sesión para acceder a esta sección.')
            return redirect('login')
        if not es_admin(request.user):
            messages.error(request, 'Acceso denegado: se requieren permisos de Administrador.')
            return redirect('inicio')
        return view_func(request, *args, **kwargs)
    return _wrapped_view




def _queryset_peliculas_optimizado():
    """
    Devuelve el queryset de películas con categoría (JOIN) y métricas calculadas
    en una sola consulta SQL, alimentando los métodos del modelo sin queries N+1.
    """
    return Pelicula.objects.select_related('categoria').annotate(
        avg_calificacion=Avg('resenas__calificacion'),
        num_resenas=Count('resenas', distinct=True),
        num_comentarios=Count(
            'resenas',
            filter=~Q(resenas__comentario__isnull=True) & ~Q(resenas__comentario__exact=''),
            distinct=True
        ),
    )




# ==========================================
# AUTENTICACIÓN Y REGISTRO
# ==========================================


def registro_usuario(request):
    if request.user.is_authenticated:
        return redirect('inicio')
    if request.method == 'POST':
        form = UserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, f'¡Bienvenido, {user.username}! Tu cuenta fue creada.')
            return redirect('inicio')
        else:
            messages.error(request, 'Revisa los datos del formulario de registro.')
    else:
        form = UserCreationForm()
    return render(request, 'registro.html', {'form': form})




def iniciar_sesion(request):
    if request.user.is_authenticated:
        return redirect('inicio')
    if request.method == 'POST':
        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            messages.success(request, f'¡Hola de nuevo, {user.username}!')
            return redirect('inicio')
        else:
            messages.error(request, 'Usuario o contraseña incorrectos.')
    else:
        form = AuthenticationForm()
    return render(request, 'login.html', {'form': form})




def cerrar_sesion(request):
    logout(request)
    messages.info(request, 'Has cerrado sesión correctamente.')
    return redirect('inicio')




# ==========================================
# INICIO Y DASHBOARD ADMINISTRATIVO (TAREA 4)
# ==========================================


def inicio(request):
    categorias = Categoria.objects.all()
    peliculas = _queryset_peliculas_optimizado().order_by('-id')
    peliculas_recientes = peliculas[:6]
    return render(request, 'inicio.html', {
        'categorias': categorias,
        'peliculas': peliculas,
        'peliculas_recientes': peliculas_recientes,
        'total_peliculas': peliculas.count(),
        'total_categorias': categorias.count(),
    })




@user_passes_test(es_admin, login_url='login')
def dashboard_admin(request):
    resumen_resenas = Resena.objects.aggregate(
        total_resenas=Count('id'),
        promedio_global=Avg('calificacion'),
        total_comentarios=Count(
            'id',
            filter=~Q(comentario__isnull=True) & ~Q(comentario__exact='')
        )
    )


    total_peliculas = Pelicula.objects.count()
    total_categorias = Categoria.objects.count()
    total_usuarios = User.objects.count()
    total_admins = User.objects.filter(Q(is_staff=True) | Q(is_superuser=True)).distinct().count()


    peliculas_con_resena = Pelicula.objects.filter(resenas__isnull=False).distinct().count()
    peliculas_sin_resena = total_peliculas - peliculas_con_resena
    porcentaje_resenadas = round((peliculas_con_resena / total_peliculas) * 100, 1) if total_peliculas > 0 else 0


    peliculas_recientes = _queryset_peliculas_optimizado().order_by('-id')[:5]


    top_peliculas = _queryset_peliculas_optimizado().filter(
        num_resenas__gt=0
    ).order_by('-avg_calificacion', '-num_resenas')[:5]


    categorias_con_conteo = Categoria.objects.annotate(
        num_peliculas=Count('peliculas')
    ).order_by('-num_peliculas', 'nombre')


    categorias_activas = categorias_con_conteo.filter(num_peliculas__gt=0).count()
    resenas_recientes = Resena.objects.select_related('pelicula', 'usuario').order_by('-fecha_creacion')[:5]


    chart_categorias_labels = [cat.nombre for cat in categorias_con_conteo]
    chart_categorias_data = [cat.num_peliculas for cat in categorias_con_conteo]


    chart_top_labels = [p.titulo[:22] + ('…' if len(p.titulo) > 22 else '') for p in top_peliculas]
    chart_top_data = [round(float(p.avg_calificacion or 0), 2) for p in top_peliculas]


    return render(request, 'dashboard.html', {
        'total_peliculas': total_peliculas,
        'total_categorias': total_categorias,
        'categorias_activas': categorias_activas,
        'total_resenas': resumen_resenas['total_resenas'] or 0,
        'total_comentarios': resumen_resenas['total_comentarios'] or 0,
        'promedio_global': round(float(resumen_resenas['promedio_global'] or 0), 1),
        'total_usuarios': total_usuarios,
        'total_admins': total_admins,
        'peliculas_con_resena': peliculas_con_resena,
        'peliculas_sin_resena': peliculas_sin_resena,
        'porcentaje_resenadas': porcentaje_resenadas,
        'peliculas_recientes': peliculas_recientes,
        'top_peliculas': top_peliculas,
        'categorias_con_conteo': categorias_con_conteo,
        'resenas_recientes': resenas_recientes,
        'chart_categorias_labels': chart_categorias_labels,
        'chart_categorias_data': chart_categorias_data,
        'chart_top_labels': chart_top_labels,
        'chart_top_data': chart_top_data,
    })




# ==========================================
# CRUD DE PELÍCULAS (CON VALIDACIÓN DE EXISTENCIAS Y MENSAJES)
# ==========================================


def lista_peliculas(request):
    q = request.GET.get('q', '').strip()
    categoria_id = request.GET.get('categoria', '').strip()


    peliculas_qs = _queryset_peliculas_optimizado().order_by('-id')


    if q:
        peliculas_qs = peliculas_qs.filter(titulo__icontains=q)


    if categoria_id:
        if not categoria_id.isdigit() or not Categoria.objects.filter(pk=categoria_id).exists():
            messages.warning(request, 'La categoría seleccionada no existe o fue eliminada.')
            return redirect('lista_peliculas')
        peliculas_qs = peliculas_qs.filter(categoria_id=categoria_id)


    if (q or categoria_id) and not peliculas_qs.exists():
        messages.info(request, 'No se encontraron películas que coincidan con tu búsqueda.')


    paginator = Paginator(peliculas_qs, 6)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)


    categorias = Categoria.objects.all().order_by('nombre')
    resumen_resenas = Resena.objects.aggregate(
        total_resenas=Count('id'),
        total_comentarios=Count(
            'id',
            filter=~Q(comentario__isnull=True) & ~Q(comentario__exact='')
        )
    )


    return render(request, 'lista_peliculas.html', {
        'peliculas': page_obj,
        'page_obj': page_obj,
        'categorias': categorias,
        'q': q,
        'categoria_seleccionada': categoria_id,
        'total_peliculas': Pelicula.objects.count(),
        'total_categorias': categorias.count(),
        'total_resenas': resumen_resenas['total_resenas'] or 0,
        'total_comentarios': resumen_resenas['total_comentarios'] or 0,
    })




@user_passes_test(es_admin, login_url='login')
def crear_pelicula(request):
    if not Categoria.objects.exists():
        messages.warning(request, 'Debes registrar al menos una categoría antes de agregar películas.')
        return redirect('crear_categoria')


    if request.method == 'POST':
        form = PeliculaForm(request.POST)
        if form.is_valid():
            titulo = form.cleaned_data['titulo'].strip()
            if Pelicula.objects.filter(titulo__iexact=titulo).exists():
                messages.warning(request, f'La película "{titulo}" ya existe en el catálogo.')
                return render(request, 'form_pelicula.html', {'form': form, 'accion': 'Agregar'})


            pelicula = form.save()
            messages.success(request, f'Película "{pelicula.titulo}" agregada correctamente.')
            return redirect('lista_peliculas')
        else:
            messages.error(request, 'No se pudo guardar la película. Verifica los campos marcados.')
    else:
        form = PeliculaForm()
    return render(request, 'form_pelicula.html', {'form': form, 'accion': 'Agregar'})




@user_passes_test(es_admin, login_url='login')
def editar_pelicula(request, pk):
    pelicula = Pelicula.objects.filter(pk=pk).first()
    if not pelicula:
        messages.error(request, 'La película que intentas editar no existe o ya fue eliminada.')
        return redirect('lista_peliculas')


    if request.method == 'POST':
        form = PeliculaForm(request.POST, instance=pelicula)
        if form.is_valid():
            titulo = form.cleaned_data['titulo'].strip()
            if Pelicula.objects.filter(titulo__iexact=titulo).exclude(pk=pelicula.pk).exists():
                messages.warning(request, f'Ya existe otra película registrada con el título "{titulo}".')
                return render(request, 'form_pelicula.html', {'form': form, 'accion': 'Editar'})


            form.save()
            messages.success(request, f'Película "{pelicula.titulo}" actualizada correctamente.')
            return redirect('lista_peliculas')
        else:
            messages.error(request, 'No se pudieron guardar los cambios. Revisa el formulario.')
    else:
        form = PeliculaForm(instance=pelicula)
    return render(request, 'form_pelicula.html', {'form': form, 'accion': 'Editar'})




@user_passes_test(es_admin, login_url='login')
def eliminar_pelicula(request, pk):
    pelicula = Pelicula.objects.filter(pk=pk).first()
    if not pelicula:
        messages.error(request, 'La película que intentas eliminar no existe o ya fue borrada.')
        return redirect('lista_peliculas')


    if request.method == 'POST':
        titulo = pelicula.titulo
        pelicula.delete()
        messages.success(request, f'Película "{titulo}" eliminada correctamente.')
        return redirect('lista_peliculas')
    return render(request, 'confirmar_eliminar.html', {
        'objeto': pelicula.titulo,
        'tipo': 'película',
        'url_cancelar': 'lista_peliculas'
    })




# ==========================================
# CRUD DE CATEGORÍAS (CON VALIDACIÓN DE EXISTENCIAS)
# ==========================================


def lista_categorias(request):
    categorias = Categoria.objects.annotate(
        num_peliculas=Count('peliculas')
    ).order_by('nombre')
    return render(request, 'lista_categorias.html', {'categorias': categorias})




@user_passes_test(es_admin, login_url='login')
def crear_categoria(request):
    if request.method == 'POST':
        form = CategoriaForm(request.POST)
        if form.is_valid():
            nombre = form.cleaned_data['nombre'].strip()
            if Categoria.objects.filter(nombre__iexact=nombre).exists():
                messages.warning(request, f'La categoría "{nombre}" ya existe.')
                return render(request, 'form_categoria.html', {'form': form, 'accion': 'Agregar'})


            categoria = form.save()
            messages.success(request, f'Categoría "{categoria.nombre}" creada correctamente.')
            return redirect('lista_categorias')
        else:
            messages.error(request, 'No se pudo crear la categoría. Revisa los datos.')
    else:
        form = CategoriaForm()
    return render(request, 'form_categoria.html', {'form': form, 'accion': 'Agregar'})




@user_passes_test(es_admin, login_url='login')
def editar_categoria(request, pk):
    categoria = Categoria.objects.filter(pk=pk).first()
    if not categoria:
        messages.error(request, 'La categoría que intentas editar no existe.')
        return redirect('lista_categorias')


    if request.method == 'POST':
        form = CategoriaForm(request.POST, instance=categoria)
        if form.is_valid():
            nombre = form.cleaned_data['nombre'].strip()
            if Categoria.objects.filter(nombre__iexact=nombre).exclude(pk=categoria.pk).exists():
                messages.warning(request, f'Ya existe otra categoría llamada "{nombre}".')
                return render(request, 'form_categoria.html', {'form': form, 'accion': 'Editar'})


            form.save()
            messages.success(request, f'Categoría "{categoria.nombre}" actualizada correctamente.')
            return redirect('lista_categorias')
        else:
            messages.error(request, 'No se pudo actualizar la categoría.')
    else:
        form = CategoriaForm(instance=categoria)
    return render(request, 'form_categoria.html', {'form': form, 'accion': 'Editar'})




@user_passes_test(es_admin, login_url='login')
def eliminar_categoria(request, pk):
    categoria = Categoria.objects.filter(pk=pk).first()
    if not categoria:
        messages.error(request, 'La categoría que intentas eliminar no existe o ya fue eliminada.')
        return redirect('lista_categorias')


    peliculas_asociadas = categoria.peliculas.count()
    if peliculas_asociadas > 0:
        messages.error(
            request,
            f'No se puede eliminar "{categoria.nombre}" porque tiene {peliculas_asociadas} película(s) asignada(s).'
        )
        return redirect('lista_categorias')


    if request.method == 'POST':
        nombre = categoria.nombre
        categoria.delete()
        messages.success(request, f'Categoría "{nombre}" eliminada correctamente.')
        return redirect('lista_categorias')
    return render(request, 'confirmar_eliminar.html', {
        'objeto': categoria.nombre,
        'tipo': 'categoría',
        'url_cancelar': 'lista_categorias'
    })




# ==========================================
# CRUD DE RESEÑAS Y CALIFICACIONES
# ==========================================


def detalle_pelicula(request, pk):
    pelicula = _queryset_peliculas_optimizado().filter(pk=pk).first()
    if not pelicula:
        messages.error(request, 'La película solicitada no existe o fue retirada del catálogo.')
        return redirect('lista_peliculas')


    resenas = pelicula.resenas.select_related('usuario').all()
    ya_reseno = request.user.is_authenticated and resenas.filter(usuario=request.user).exists()


    if request.method == 'POST':
        if not request.user.is_authenticated:
            messages.error(request, 'Debes iniciar sesión para dejar una reseña.')
            return redirect('login')
        if ya_reseno:
            messages.warning(request, 'Ya publicaste una reseña para esta película. Puedes editarla abajo.')
            return redirect('detalle_pelicula', pk=pk)


        form = ResenaForm(request.POST)
        if form.is_valid():
            try:
                resena = form.save(commit=False)
                resena.pelicula = pelicula
                resena.usuario = request.user
                resena.save()
                messages.success(request, '¡Tu reseña y calificación se publicaron correctamente!')
            except IntegrityError:
                messages.warning(request, 'Ya existe una reseña tuya para esta película.')
            return redirect('detalle_pelicula', pk=pk)
        else:
            messages.error(request, 'Revisa tu calificación y comentario antes de publicar.')
    else:
        form = ResenaForm()


    return render(request, 'detalle_pelicula.html', {
        'pelicula': pelicula,
        'resenas': resenas,
        'form': form,
        'ya_reseno': ya_reseno,
        'total_resenas': pelicula.total_resenas(),
        'total_comentarios': pelicula.total_comentarios(),
        'promedio_calificacion': pelicula.promedio_calificacion(),
    })




@login_required
def editar_resena(request, pk):
    resena = Resena.objects.filter(pk=pk).first()
    if not resena:
        messages.error(request, 'La reseña que intentas editar no existe.')
        return redirect('lista_peliculas')


    if resena.usuario != request.user and not es_admin(request.user):
        messages.error(request, 'No tienes permiso para editar esta reseña.')
        return redirect('detalle_pelicula', pk=resena.pelicula.pk)


    if request.method == 'POST':
        form = ResenaForm(request.POST, instance=resena)
        if form.is_valid():
            form.save()
            messages.success(request, 'Reseña actualizada correctamente.')
            return redirect('detalle_pelicula', pk=resena.pelicula.pk)
    else:
        form = ResenaForm(instance=resena)


    return render(request, 'form_resena.html', {'form': form, 'resena': resena})




@login_required
def eliminar_resena(request, pk):
    resena = Resena.objects.filter(pk=pk).first()
    if not resena:
        messages.error(request, 'La reseña que intentas eliminar no existe o ya fue eliminada.')
        return redirect('lista_peliculas')


    pelicula_pk = resena.pelicula.pk
    if resena.usuario != request.user and not es_admin(request.user):
        messages.error(request, 'No tienes permiso para eliminar esta reseña.')
        return redirect('detalle_pelicula', pk=pelicula_pk)


    if request.method == 'POST':
        resena.delete()
        messages.success(request, 'Reseña eliminada correctamente.')
        return redirect('detalle_pelicula', pk=pelicula_pk)


    return render(request, 'confirmar_eliminar.html', {
        'objeto': f'la reseña de "{resena.pelicula.titulo}"',
        'tipo': 'reseña',
        'url_cancelar': 'detalle_pelicula'
    })